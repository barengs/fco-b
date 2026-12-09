"""
Views for blockchain functionality (Presentation Layer)
Delegates blockchain operations to BlockchainApplicationService.
"""

import logging
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from drf_spectacular.utils import extend_schema

from .application.blockchain_service import BlockchainApplicationService
from .serializers import FishCatchTransactionSerializer, BlockchainBlockSerializer

_blockchain_service = BlockchainApplicationService()
logger = logging.getLogger(__name__)


def _is_privileged_chain_viewer(user) -> bool:
    return bool(
        user
        and user.is_authenticated
        and (
            getattr(user, 'role', '') in ('admin', 'superadmin', 'regulator')
            or user.is_staff
            or user.is_superuser
        )
    )


@extend_schema(
    tags=['Blockchain'],
    summary='Get Blockchain Status',
    description='Retrieve the status and verification of the blockchain'
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def blockchain_status(request):
    """Get the status and verification of the blockchain"""
    try:
        data = _blockchain_service.get_status()
        return Response(data)
    except Exception:
        logger.exception("Gagal memuat status blockchain")
        return Response(
            {'error': 'Gagal memuat status blockchain.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@extend_schema(
    tags=['Blockchain'],
    summary='Get All Blockchain Transactions',
    description='Retrieve all fish catch transactions recorded in the blockchain'
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def blockchain_transactions(request):
    """Get fish catch transactions recorded in the blockchain (scoped for owners/captains)"""
    try:
        transactions = _blockchain_service.get_transactions_queryset()
        user = request.user
        if not _is_privileged_chain_viewer(user):
            user_owner = getattr(user, 'owner', None)
            user_captain = getattr(user, 'captain', None)
            if user_owner is not None:
                transactions = transactions.filter(fish_catch__ship__owner_id=user_owner.id)
            elif user_captain is not None:
                transactions = transactions.filter(fish_catch__ship__captain_id=user_captain.id)
            else:
                transactions = transactions.none()
        serializer = FishCatchTransactionSerializer(transactions, many=True)
        return Response(serializer.data)
    except Exception:
        logger.exception("Gagal memuat daftar transaksi blockchain")
        return Response(
            {'error': 'Gagal memuat daftar transaksi blockchain.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@extend_schema(
    tags=['Blockchain'],
    summary='Get Blockchain Blocks',
    description='Retrieve all blocks in the blockchain'
)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def blockchain_blocks(request):
    """Get blocks in the blockchain (scoped to own vessel blocks for owners/captains)"""
    try:
        blocks = _blockchain_service.get_blocks_queryset()
        user = request.user
        if not _is_privileged_chain_viewer(user):
            user_owner = getattr(user, 'owner', None)
            user_captain = getattr(user, 'captain', None)
            if user_owner is not None:
                blocks = blocks.filter(
                    transactions__fish_catch__ship__owner_id=user_owner.id
                ).distinct()
            elif user_captain is not None:
                blocks = blocks.filter(
                    transactions__fish_catch__ship__captain_id=user_captain.id
                ).distinct()
            else:
                blocks = blocks.none()
        serializer = BlockchainBlockSerializer(blocks, many=True)
        return Response(serializer.data)
    except Exception:
        logger.exception("Gagal memuat daftar blok blockchain")
        return Response(
            {'error': 'Gagal memuat daftar blok blockchain.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
