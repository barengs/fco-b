from rest_framework import serializers
from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
from owners.models import Owner, Captain
from ships.models import Ship
from admin_module.models import AdminProfile
from django.core.exceptions import ObjectDoesNotExist

User = get_user_model()


class UserRegistrationSerializer(serializers.ModelSerializer):
    """Serializer for user registration"""
    password = serializers.CharField(write_only=True, min_length=8, error_messages={'required': 'Kata sandi wajib diisi.', 'min_length': 'Kata sandi minimal 8 karakter.'})
    password_confirm = serializers.CharField(write_only=True, min_length=8, error_messages={'required': 'Konfirmasi kata sandi wajib diisi.', 'min_length': 'Konfirmasi kata sandi minimal 8 karakter.'})
    role = serializers.ChoiceField(
        choices=[('owner', 'Pemilik Kapal (Owner)'), ('captain', 'Nahkoda (Captain)')],
        default='owner',
        required=False,
        help_text="Peran pendaftaran pengguna: 'owner' (default) atau 'captain'",
        error_messages={'invalid_choice': 'Peran yang dipilih tidak valid.'}
    )
    full_name = serializers.CharField(max_length=200, required=False, error_messages={'max_length': 'Nama lengkap maksimal 200 karakter.'})
    contact_info = serializers.CharField(required=False, allow_blank=True)
    address = serializers.CharField(required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, error_messages={'max_length': 'Nomor telepon maksimal 20 karakter.'})
    ship_code = serializers.CharField(max_length=100, required=False, allow_blank=True, write_only=True, error_messages={'max_length': 'Kode kapal maksimal 100 karakter.'})
    license_number = serializers.CharField(max_length=50, required=False, allow_blank=True, write_only=True, error_messages={'max_length': 'Nomor lisensi maksimal 50 karakter.'})
    years_of_experience = serializers.IntegerField(required=False, min_value=0, default=0, write_only=True)
    owner_type = serializers.ChoiceField(
        choices=[('individual', 'Individual'), ('company', 'Company')],
        required=False,
        default='individual',
        error_messages={'invalid_choice': 'Tipe pemilik tidak valid.'}
    )
    
    username = serializers.CharField(error_messages={'required': 'Username wajib diisi.', 'blank': 'Username tidak boleh kosong.'})
    email = serializers.EmailField(error_messages={'required': 'Email wajib diisi.', 'invalid': 'Format email tidak valid.'})

    class Meta:
        model = User
        fields = ('username', 'email', 'password', 'password_confirm', 'role',
                  'full_name', 'contact_info', 'address', 'phone', 'ship_code',
                  'license_number', 'years_of_experience', 'owner_type')
    
    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({"password_confirm": "Konfirmasi kata sandi tidak cocok."})

        # Allow self-registration only for owner and captain
        allowed_roles = ['owner', 'captain']
        role = attrs.get('role', 'owner')  # Default to owner if not provided
        attrs['role'] = role

        if role not in allowed_roles:
            raise serializers.ValidationError(
                "Pendaftaran mandiri hanya tersedia untuk Pemilik Kapal (owner) dan Nahkoda (captain). "
                "Hubungi administrator untuk membuat akun pengawas atau admin."
            )

        return attrs
    
    def create(self, validated_data):
        # Remove password_confirm as it's not needed for user creation
        validated_data.pop('password_confirm')
        
        # Extract profile data
        full_name = validated_data.pop('full_name', '')
        contact_info = validated_data.pop('contact_info', '')
        address = validated_data.pop('address', '')
        phone = validated_data.pop('phone', '')
        ship_code = validated_data.pop('ship_code', None)
        owner_type = validated_data.pop('owner_type', 'individual')
        
        # Set default role if not provided
        if 'role' not in validated_data or not validated_data['role']:
            validated_data['role'] = 'owner'

        # Double-check role is allowed (safety measure)
        role = validated_data.get('role', 'owner')
        if role not in ['owner', 'captain']:
            raise serializers.ValidationError(f"Peran '{role}' tidak tersedia untuk pendaftaran mandiri.")

        # Create user with hashed password
        user = User.objects.create_user(**validated_data)

        # Create related profile based on role
        if role == 'owner':
            # Create owner profile
            owner = Owner._default_manager.create(  # type: ignore
                full_name=full_name or validated_data.get('username', ''),
                owner_type=owner_type,  # Default to individual
                contact_info=contact_info,
                email=validated_data.get('email', ''),
                phone=phone,
                address=address
            )
            user.owner = owner
            user.save()
            
            # If ship code is provided, update the ship with this owner
            if ship_code:
                try:
                    ship = Ship._default_manager.get(registration_number=ship_code)  # type: ignore
                    ship.owner = owner
                    ship.save()
                except Ship._default_manager.model.DoesNotExist:
                    # Log the error but don't fail registration
                    pass
                    
        elif role == 'captain':
            # Cari kapal dan pemilik resmi jika ship_code diberikan
            owner = None
            ship = None
            if ship_code:
                try:
                    ship = Ship._default_manager.get(registration_number=ship_code)  # type: ignore
                    if ship and ship.owner:
                        owner = ship.owner
                except Exception:
                    pass

            # Jika kapal tidak memiliki pemilik, gunakan pemilik resmi yang sudah ada di sistem
            if not owner:
                owner = Owner._default_manager.exclude(full_name__startswith='Owner of ').first()  # type: ignore

            # Jika belum ada pemilik sama sekali di database, buat profil pemilik default
            if not owner:
                owner = Owner._default_manager.create(  # type: ignore
                    full_name=full_name or validated_data.get('username', ''),
                    owner_type='individual',
                    contact_info=contact_info,
                    email=validated_data.get('email', ''),
                    phone=phone,
                    address=address
                )

            # Create captain profile
            captain = Captain._default_manager.create(  # type: ignore
                full_name=full_name or validated_data.get('username', ''),
                license_number=f"LIC{user.id}",  # Placeholder license number
                owner=owner,
                user=user,
                contact_info=contact_info,
                email=validated_data.get('email', ''),
                phone=phone,
                address=address
            )
            user.captain = captain
            user.save()
            
            # If ship is found, update the ship with this captain
            if ship:
                ship.captain = captain
                ship.save()


        return user


class AuthTokenSerializer(serializers.Serializer):
    """Serializer for user authentication token"""
    username = serializers.CharField(error_messages={'required': 'Username wajib diisi.', 'blank': 'Username tidak boleh kosong.'})
    password = serializers.CharField(
        style={'input_type': 'password'},
        trim_whitespace=False,
        error_messages={'required': 'Kata sandi wajib diisi.', 'blank': 'Kata sandi tidak boleh kosong.'}
    )
    remember_me = serializers.BooleanField(required=False, default=True)

    def validate(self, attrs):
        # Override to prevent automatic authentication validation
        # We'll handle authentication in the view
        return attrs


class RefreshTokenInputSerializer(serializers.Serializer):
    """Serializer for refreshing authentication token"""
    refresh_token = serializers.CharField(
        help_text="Token refresh yang diterima saat login",
        error_messages={'required': 'Refresh token wajib diisi.'}
    )


class PasswordResetRequestSerializer(serializers.Serializer):
    """Serializer untuk meminta kode OTP reset kata sandi"""
    identifier = serializers.CharField(
        help_text="Email terdaftar, username, atau nomor registrasi kapal (contoh: REG-0412)",
        error_messages={'required': 'Email atau nomor registrasi kapal wajib diisi.'}
    )


class PasswordResetVerifySerializer(serializers.Serializer):
    """Serializer untuk memverifikasi kode OTP 6 digit"""
    identifier = serializers.CharField(error_messages={'required': 'Email atau nomor registrasi kapal wajib diisi.'})
    otp = serializers.CharField(
        max_length=6,
        min_length=6,
        help_text="Kode verifikasi OTP 6 digit",
        error_messages={'required': 'Kode OTP 6 digit wajib diisi.'}
    )


class PasswordResetConfirmSerializer(serializers.Serializer):
    """Serializer untuk menetapkan kata sandi baru"""
    identifier = serializers.CharField(required=False, allow_blank=True, default='')
    otp = serializers.CharField(max_length=6, required=False, allow_blank=True, default='')
    reset_token = serializers.CharField(required=False, allow_blank=True, default='')
    new_password = serializers.CharField(
        write_only=True,
        min_length=8,
        help_text="Kata sandi baru minimal 8 karakter",
        error_messages={'required': 'Kata sandi baru wajib diisi.', 'min_length': 'Kata sandi baru minimal 8 karakter.'}
    )
    confirm_password = serializers.CharField(
        write_only=True,
        min_length=8,
        help_text="Konfirmasi kata sandi baru",
        error_messages={'required': 'Konfirmasi kata sandi baru wajib diisi.'}
    )

    def validate(self, attrs):
        if attrs.get('new_password') != attrs.get('confirm_password'):
            raise serializers.ValidationError({"confirm_password": "Konfirmasi kata sandi tidak cocok."})
        return attrs


class ProfileUpdateSerializer(serializers.Serializer):
    """Serializer for updating the authenticated user's own profile."""

    full_name = serializers.CharField(max_length=200, required=False, allow_blank=False)
    email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    department = serializers.CharField(max_length=100, required=False, allow_blank=True)
    position = serializers.CharField(max_length=100, required=False, allow_blank=True)
    owner_type = serializers.ChoiceField(
        choices=[('individual', 'Perorangan'), ('company', 'Perusahaan')],
        required=False,
    )
    address = serializers.CharField(required=False, allow_blank=True)
    contact_info = serializers.CharField(required=False, allow_blank=True)
    years_of_experience = serializers.IntegerField(min_value=0, max_value=80, required=False)
    auto_lock_minutes = serializers.IntegerField(min_value=0, max_value=1440, required=False)


class ChangePasswordSerializer(serializers.Serializer):
    """Serializer for changing the authenticated user's password."""

    current_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        error_messages={'required': 'Kata sandi saat ini wajib diisi.'},
    )
    new_password = serializers.CharField(
        write_only=True,
        min_length=8,
        trim_whitespace=False,
        error_messages={
            'required': 'Kata sandi baru wajib diisi.',
            'min_length': 'Kata sandi baru minimal 8 karakter.',
        },
    )
    confirm_password = serializers.CharField(
        write_only=True,
        min_length=8,
        trim_whitespace=False,
        error_messages={'required': 'Konfirmasi kata sandi wajib diisi.'},
    )

    def validate(self, attrs):
        if attrs.get('new_password') != attrs.get('confirm_password'):
            raise serializers.ValidationError(
                {'confirm_password': 'Konfirmasi kata sandi belum cocok.'}
            )
        return attrs
