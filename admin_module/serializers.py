from rest_framework import serializers
from .menu_catalog import is_menu_allowed_for_role, normalize_menu_url
from .models import Role, UserRole, Menu, RoleMenu, AdminProfile
from owners.models import CustomUser


class RegulatorRegistrationSerializer(serializers.Serializer):
    """Serializer for regulator registration by admin"""
    username = serializers.CharField(
        max_length=150,
        help_text="Username untuk regulator (harus unik)"
    )
    email = serializers.EmailField(
        help_text="Email regulator (harus unik)"
    )
    password = serializers.CharField(
        write_only=True,
        min_length=8,
        help_text="Password untuk regulator (minimal 8 karakter)"
    )
    full_name = serializers.CharField(
        max_length=200,
        help_text="Nama lengkap regulator"
    )
    phone = serializers.CharField(
        max_length=20,
        required=False,
        allow_blank=True,
        help_text="Nomor telepon regulator"
    )
    department = serializers.CharField(
        max_length=100,
        required=False,
        default="Regulator",
        help_text="Departemen regulator (default: Regulator)"
    )
    position = serializers.CharField(
        max_length=100,
        required=False,
        default="Regulator Kuota",
        help_text="Posisi regulator (default: Regulator Kuota)"
    )

    def validate_username(self, value):
        if CustomUser.objects.filter(username=value).exists():
            raise serializers.ValidationError("Username sudah dipakai.")
        return value

    def validate_email(self, value):
        if CustomUser.objects.filter(email=value).exists():
            raise serializers.ValidationError("Email sudah terdaftar.")
        return value


class RegulatorRegistrationResponseSerializer(serializers.Serializer):
    """Response serializer for regulator registration"""
    message = serializers.CharField(help_text="Pesan sukses pendaftaran")
    user_id = serializers.IntegerField(help_text="ID pengguna yang dibuat")
    username = serializers.CharField(help_text="Username regulator")
    role = serializers.CharField(help_text="Role pengguna")
    full_name = serializers.CharField(help_text="Nama lengkap regulator")
    email = serializers.EmailField(help_text="Email regulator")
from django.contrib.auth.models import Permission

class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ['id', 'name', 'codename', 'content_type']

class RoleSerializer(serializers.ModelSerializer):
    permissions = PermissionSerializer(many=True, read_only=True)
    permissions_ids = serializers.PrimaryKeyRelatedField(
        queryset=Permission.objects.all(), 
        many=True, 
        write_only=True,
        source='permissions',
        required=False
    )
    
    class Meta:
        model = Role
        fields = ['id', 'name', 'description', 'permissions', 'permissions_ids', 'created_at', 'updated_at']

class UserRoleSerializer(serializers.ModelSerializer):
    user = serializers.StringRelatedField(read_only=True)
    role = serializers.StringRelatedField(read_only=True)
    
    class Meta:
        model = UserRole
        fields = ['id', 'user', 'role', 'assigned_at']

class MenuSerializer(serializers.ModelSerializer):
    children = serializers.SerializerMethodField()

    class Meta:
        model = Menu
        fields = ['id', 'name', 'url', 'icon', 'parent', 'order', 'is_active', 'children', 'created_at', 'updated_at']

    def validate_url(self, value):
        if value is None or not str(value).strip():
            return value
        normalized = normalize_menu_url(value)
        qs = Menu.objects.filter(is_active=True, url__iexact=normalized)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                f"Menu dengan URL rute '{normalized}' sudah terdaftar."
            )
        return normalized

    def get_children(self, obj):
        # Return serialized children
        children = obj.children.filter(is_active=True)
        return MenuSerializer(children, many=True, context=self.context).data

class RoleMenuSerializer(serializers.ModelSerializer):
    role = serializers.StringRelatedField(read_only=True)
    menu = serializers.StringRelatedField(read_only=True)
    
    class Meta:
        model = RoleMenu
        fields = ['id', 'role', 'menu', 'can_view', 'can_create', 'can_edit', 'can_delete', 'assigned_at']

    def validate(self, attrs):
        if self.instance is not None and not is_menu_allowed_for_role(
            self.instance.role.name, self.instance.menu.url
        ):
            raise serializers.ValidationError(
                f"Menu '{self.instance.menu.name}' tidak dapat ditetapkan ke peran "
                f"'{self.instance.role.name}' karena berada di luar cakupan akses peran tersebut."
            )
        return attrs

class AdminUserSerializer(serializers.ModelSerializer):
    admin_profile = serializers.SerializerMethodField()
    role = serializers.CharField(read_only=True)
    
    class Meta:
        model = CustomUser
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'role', 'is_superuser', 'is_active', 'date_joined', 'admin_profile']
    
    def get_admin_profile(self, obj):
        try:
            profile = obj.admin_profile
            return {
                'full_name': profile.full_name,
                'email': profile.email,
                'phone': profile.phone,
                'department': profile.department,
                'position': profile.position
            }
        except AttributeError:
            return None


class AdminRegistrationSerializer(serializers.ModelSerializer):
    """Serializer for admin user registration with profile"""
    # User fields
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=8)
    email = serializers.EmailField(required=False)
    
    # Profile fields
    full_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    department = serializers.CharField(max_length=100, required=False, allow_blank=True)
    position = serializers.CharField(max_length=100, required=False, allow_blank=True)
    
    # Role field - allow selection of admin roles
    role = serializers.PrimaryKeyRelatedField(
        queryset=Role._default_manager.all(),
        required=False,
        help_text="Select a specific admin role for this user",
        allow_null=True
    )
    
    class Meta:
        model = CustomUser
        fields = ['username', 'password', 'email', 'full_name', 'phone', 'department', 'position', 'role']
    
    def create(self, validated_data):
        # Extract profile data
        profile_data = {
            'full_name': validated_data.pop('full_name', None),
            'email': validated_data.pop('email', None),
            'phone': validated_data.pop('phone', None),
            'department': validated_data.pop('department', None),
            'position': validated_data.pop('position', None),
        }
        
        # Extract role data
        selected_role = validated_data.pop('role', None)
        is_super = bool(selected_role and getattr(selected_role, 'name', '').lower() == 'superadmin')
        base_role = 'superadmin' if is_super else 'admin'
        
        # Create the user
        user = CustomUser.objects.create_user(
            username=validated_data['username'],
            password=validated_data['password'],
            email=validated_data.get('email', ''),
            role=base_role
        )
        if is_super:
            user.is_superuser = True
            user.is_staff = True
            user.save()
        else:
            user.is_superuser = False
            user.is_staff = True
            user.save()
        
        # Create the admin profile
        AdminProfile(user=user, **{k: v for k, v in profile_data.items() if v}).save()
        
        # Assign role to user
        target_role = selected_role or Role.objects.filter(name=base_role).first()
        if target_role:
            UserRole._default_manager.get_or_create(
                user=user,
                role=target_role
            )
        
        return user


class AdminUserUpdateSerializer(serializers.Serializer):
    """Serializer for updating superadmin, staff/admin, or regulator user accounts."""

    email = serializers.EmailField(required=False, allow_blank=True)
    password = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
        min_length=8,
    )
    is_active = serializers.BooleanField(required=False)
    full_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    department = serializers.CharField(max_length=100, required=False, allow_blank=True)
    position = serializers.CharField(max_length=100, required=False, allow_blank=True)

    def validate_email(self, value):
        cleaned = (value or '').strip()
        if not cleaned:
            return ''
        qs = CustomUser.objects.filter(email__iexact=cleaned)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('Email sudah digunakan akun lain.')
        return cleaned

    def update(self, instance, validated_data):
        user_fields = []
        if 'email' in validated_data:
            instance.email = validated_data['email']
            user_fields.append('email')
        if 'is_active' in validated_data:
            instance.is_active = validated_data['is_active']
            user_fields.append('is_active')
        password = validated_data.get('password')
        if password:
            instance.set_password(password)
            user_fields.append('password')
        if user_fields:
            instance.save(update_fields=user_fields)

        profile_keys = ('full_name', 'phone', 'department', 'position', 'email')
        if any(k in validated_data for k in profile_keys):
            profile, _ = AdminProfile.objects.get_or_create(
                user=instance,
                defaults={
                    'full_name': instance.username,
                    'email': instance.email or '',
                },
            )
            profile_fields = []
            for key in ('full_name', 'phone', 'department', 'position'):
                if key in validated_data:
                    setattr(profile, key, validated_data[key])
                    profile_fields.append(key)
            if 'email' in validated_data:
                profile.email = validated_data['email']
                profile_fields.append('email')
            if profile_fields:
                profile.save(update_fields=profile_fields)
            instance.admin_profile = profile

        return instance

