"""
TCN (Temporal Convolutional Network) Quota Predictor
Deep Learning baseline/challenger built with PyTorch using causal dilated
1D convolutions and residual blocks for monthly vessel catch forecasting.
"""

import copy
import math
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import torch
import torch.nn as nn
from torch.nn.utils.parametrizations import weight_norm
from sklearn.preprocessing import MinMaxScaler


class Chomp1d(nn.Module):
    """Trim right-side padding so 1D convolutions remain strictly causal."""

    def __init__(self, chomp_size: int):
        super().__init__()
        self.chomp_size = chomp_size

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if self.chomp_size == 0:
            return x
        return x[:, :, :-self.chomp_size].contiguous()


class TemporalBlock(nn.Module):
    """Residual dilated causal convolution block following Bai et al. (2018)."""

    def __init__(
        self,
        n_inputs: int,
        n_outputs: int,
        kernel_size: int,
        stride: int,
        dilation: int,
        padding: int,
        dropout: float = 0.1,
    ):
        super().__init__()
        self.conv1 = weight_norm(
            nn.Conv1d(
                n_inputs,
                n_outputs,
                kernel_size,
                stride=stride,
                padding=padding,
                dilation=dilation,
            )
        )
        self.chomp1 = Chomp1d(padding)
        self.relu1 = nn.ReLU()
        self.dropout1 = nn.Dropout(dropout)

        self.conv2 = weight_norm(
            nn.Conv1d(
                n_outputs,
                n_outputs,
                kernel_size,
                stride=stride,
                padding=padding,
                dilation=dilation,
            )
        )
        self.chomp2 = Chomp1d(padding)
        self.relu2 = nn.ReLU()
        self.dropout2 = nn.Dropout(dropout)

        self.net = nn.Sequential(
            self.conv1,
            self.chomp1,
            self.relu1,
            self.dropout1,
            self.conv2,
            self.chomp2,
            self.relu2,
            self.dropout2,
        )
        self.downsample = (
            nn.Conv1d(n_inputs, n_outputs, 1) if n_inputs != n_outputs else None
        )
        self.relu = nn.ReLU()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out = self.net(x)
        res = x if self.downsample is None else self.downsample(x)
        return self.relu(out + res)


class TCNNetwork(nn.Module):
    """Multi-layer Temporal Convolutional Network with scalar projection head."""

    def __init__(
        self,
        num_inputs: int = 3,
        num_channels: Optional[List[int]] = None,
        kernel_size: int = 3,
        dropout: float = 0.1,
    ):
        super().__init__()
        if num_channels is None:
            num_channels = [24, 24, 24]

        layers: List[nn.Module] = []
        for i, out_ch in enumerate(num_channels):
            dilation = 2 ** i
            in_ch = num_inputs if i == 0 else num_channels[i - 1]
            padding = (kernel_size - 1) * dilation
            layers.append(
                TemporalBlock(
                    n_inputs=in_ch,
                    n_outputs=out_ch,
                    kernel_size=kernel_size,
                    stride=1,
                    dilation=dilation,
                    padding=padding,
                    dropout=dropout,
                )
            )

        self.network = nn.Sequential(*layers)
        self.head = nn.Linear(num_channels[-1], 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x shape: (batch, channels, seq_len)
        features = self.network(x)
        last_step = features[:, :, -1]
        return self.head(last_step)


class TCNQuotaPredictor:
    """
    TCN-based quota forecasting model with cyclical calendar encoding,
    chronological validation split, early stopping, and autoregressive rollout.
    """

    def __init__(
        self,
        lookback_months: int = 6,
        num_channels: Optional[List[int]] = None,
        kernel_size: int = 3,
        dropout: float = 0.1,
        learning_rate: float = 0.008,
        random_seed: int = 42,
    ):
        self.lookback_months = lookback_months
        self.num_channels = num_channels or [24, 24, 24]
        self.kernel_size = kernel_size
        self.dropout = dropout
        self.learning_rate = learning_rate
        self.random_seed = random_seed

        self.scaler = MinMaxScaler(feature_range=(-1, 1))
        self.model: Optional[TCNNetwork] = None
        self.start_month_index: int = 0
        self.period: int = 12
        self.training_metrics: Dict[str, Any] = {}
        self._fallback_mean: float = 0.0
        self._active_lookback: int = lookback_months

    @staticmethod
    def level_to_epochs(level: int) -> int:
        """Map user precision level (1-5) to PyTorch TCN training epochs."""
        mapping = {
            1: 30,
            2: 60,
            3: 100,
            4: 150,
            5: 200,
        }
        return mapping.get(level, 200)

    def _encode_sequence(self, scaled_series: np.ndarray, offset: int = 0) -> np.ndarray:
        """Encode 1D scaled values with cyclical month sine/cosine channels: shape (3, T)."""
        n = len(scaled_series)
        channels = np.zeros((3, n), dtype=np.float32)
        channels[0, :] = scaled_series
        for i in range(n):
            phase = (self.start_month_index + offset + i) % self.period
            angle = 2.0 * math.pi * (phase / float(self.period))
            channels[1, i] = math.sin(angle)
            channels[2, i] = math.cos(angle)
        return channels

    def _create_sequences(
        self, scaled_data: np.ndarray, lookback: int
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Create supervised sliding windows (N, 3, lookback) and scalar targets (N, 1)."""
        X_list: List[np.ndarray] = []
        y_list: List[float] = []
        for i in range(len(scaled_data) - lookback):
            window_vals = scaled_data[i:i + lookback]
            X_list.append(self._encode_sequence(window_vals, offset=i))
            y_list.append(float(scaled_data[i + lookback]))
        return np.asarray(X_list, dtype=np.float32), np.asarray(y_list, dtype=np.float32).reshape(-1, 1)

    def fit(
        self,
        historical_data: Sequence[float],
        epoch_level: int = 5,
        early_stopping: bool = True,
        patience: int = 20,
        validation_split: float = 0.2,
        start_month: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Train PyTorch TCN with early stopping and best-weight restoration."""
        series = np.asarray(list(historical_data), dtype=float)
        self._fallback_mean = float(np.mean(series)) if len(series) > 0 else 0.0

        if len(series) < 5:
            return {"method": "average", "value": self._fallback_mean}

        eff_lookback = min(self.lookback_months, max(2, len(series) - 3))
        self._active_lookback = eff_lookback
        self.start_month_index = ((start_month - 1) % self.period) if start_month else 0

        try:
            torch.set_num_threads(1)
        except RuntimeError:
            pass
        torch.manual_seed(self.random_seed)
        np.random.seed(self.random_seed)

        scaled_data = self.scaler.fit_transform(series.reshape(-1, 1)).flatten()
        X, y = self._create_sequences(scaled_data, eff_lookback)
        if len(X) < 2:
            return {"method": "insufficient_data", "value": float(series[-1])}

        split_idx = max(1, int(len(X) * (1.0 - validation_split)))
        if split_idx >= len(X):
            split_idx = len(X) - 1

        X_train = torch.tensor(X[:split_idx], dtype=torch.float32)
        y_train = torch.tensor(y[:split_idx], dtype=torch.float32)
        X_val = torch.tensor(X[split_idx:], dtype=torch.float32)
        y_val = torch.tensor(y[split_idx:], dtype=torch.float32)

        self.model = TCNNetwork(
            num_inputs=3,
            num_channels=self.num_channels,
            kernel_size=self.kernel_size,
            dropout=self.dropout,
        )
        optimizer = torch.optim.AdamW(
            self.model.parameters(), lr=self.learning_rate, weight_decay=1e-4
        )
        criterion = nn.MSELoss()

        max_epochs = self.level_to_epochs(epoch_level)
        train_losses: List[float] = []
        val_losses: List[float] = []

        best_val_loss = float("inf")
        best_state = copy.deepcopy(self.model.state_dict())
        patience_counter = 0
        epochs_used = 0
        early_stopped = False

        start_time = time.time()

        for epoch in range(max_epochs):
            self.model.train()
            optimizer.zero_grad()
            preds = self.model(X_train)
            loss = criterion(preds, y_train)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(self.model.parameters(), max_norm=1.0)
            optimizer.step()
            train_loss = float(loss.item())
            train_losses.append(train_loss)

            self.model.eval()
            with torch.no_grad():
                if len(X_val) > 0:
                    val_preds = self.model(X_val)
                    val_loss = float(criterion(val_preds, y_val).item())
                else:
                    val_loss = train_loss
            val_losses.append(val_loss)
            epochs_used = epoch + 1

            if val_loss < best_val_loss - 1e-6:
                best_val_loss = val_loss
                best_state = copy.deepcopy(self.model.state_dict())
                patience_counter = 0
            else:
                patience_counter += 1

            if early_stopping and patience_counter >= patience:
                early_stopped = True
                break

        self.model.load_state_dict(best_state)
        self.model.eval()

        total_training_time = time.time() - start_time

        # Compute confidence on unscaled validation RMSE
        with torch.no_grad():
            if len(X_val) > 0:
                val_scaled = self.model(X_val).numpy().reshape(-1, 1)
                val_unscaled = self.scaler.inverse_transform(val_scaled).flatten()
                y_val_unscaled = self.scaler.inverse_transform(y_val.numpy()).flatten()
                val_rmse = float(np.sqrt(np.mean((val_unscaled - y_val_unscaled) ** 2)))
            else:
                val_rmse = float(np.sqrt(best_val_loss))

        mean_scale = float(np.mean(np.abs(series))) + 1e-8
        confidence_score = max(0.1, min(0.99, 1.0 - (val_rmse / mean_scale)))

        self.training_metrics = {
            "model_type": "tcn",
            "epoch_level": epoch_level,
            "epochs_used": epochs_used,
            "max_epochs": max_epochs,
            "train_losses": [round(v, 6) for v in train_losses[-20:]],
            "val_losses": [round(v, 6) for v in val_losses[-20:]],
            "best_val_loss": round(best_val_loss, 6),
            "total_training_time": total_training_time,
            "confidence_score": round(confidence_score, 4),
            "early_stopped": early_stopped,
        }

        return {
            "method": "tcn",
            "trained": True,
            "metrics": self.training_metrics,
        }

    def predict(self, historical_data: Sequence[float], steps: int = 12) -> List[float]:
        """Autoregressively forecast `steps` future months using trained TCN."""
        series = np.asarray(list(historical_data), dtype=float)
        eff_lookback = getattr(self, "_active_lookback", self.lookback_months)
        if self.model is None or len(series) < eff_lookback:
            base = float(series[-1]) if len(series) > 0 else self._fallback_mean
            return [max(0.0, base)] * steps

        scaled_history = self.scaler.transform(series.reshape(-1, 1)).flatten()
        window_vals = list(scaled_history[-eff_lookback:])
        start_offset = len(scaled_history) - eff_lookback

        self.model.eval()
        scaled_preds: List[float] = []

        with torch.no_grad():
            for step in range(steps):
                encoded = self._encode_sequence(
                    np.asarray(window_vals[-eff_lookback:], dtype=np.float32),
                    offset=start_offset + step,
                )
                tensor_x = torch.tensor(encoded, dtype=torch.float32).unsqueeze(0)
                pred_scaled = float(self.model(tensor_x).item())
                # Keep predictions within reasonable normalized bounds during multi-step rollout
                pred_scaled = max(-1.5, min(1.5, pred_scaled))
                scaled_preds.append(pred_scaled)
                window_vals.append(pred_scaled)

        unscaled = self.scaler.inverse_transform(
            np.asarray(scaled_preds, dtype=float).reshape(-1, 1)
        ).flatten()
        return [max(0.0, float(v)) for v in unscaled]
