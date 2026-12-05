"""
Authentication serializers.
"""

from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.contrib.auth import get_user_model

User = get_user_model()

CHURCH_ADMIN_ASSIGNABLE_ROLES = ('admin', 'member')


class ChurchBasicSerializer(serializers.Serializer):
    """Basic church info for user serializer."""
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    subdomain = serializers.CharField(read_only=True)
    email = serializers.EmailField(read_only=True)
    plan = serializers.CharField(read_only=True)
    subscription_status = serializers.CharField(read_only=True)
    trial_started_at = serializers.DateTimeField(read_only=True, allow_null=True)
    trial_end_date = serializers.DateTimeField(read_only=True, allow_null=True)
    subscription_start_date = serializers.DateTimeField(read_only=True, allow_null=True)
    subscription_end_date = serializers.DateTimeField(read_only=True, allow_null=True)
    grace_period_days = serializers.IntegerField(read_only=True, allow_null=True)
    bypass_subscription_check = serializers.BooleanField(read_only=True, allow_null=True)
    # What the dashboard needs straight after sign-in: which modules are switched
    # on (church.features['modules']) and the contact details it shows.
    denomination = serializers.CharField(read_only=True)
    address = serializers.CharField(read_only=True)
    phone = serializers.CharField(read_only=True)
    website = serializers.CharField(read_only=True)
    features = serializers.JSONField(read_only=True)


class UserSerializer(serializers.ModelSerializer):
    """User serializer."""
    
    church_name = serializers.CharField(source='church.name', read_only=True, allow_null=True)
    church_details = serializers.SerializerMethodField()
    password = serializers.CharField(write_only=True, required=False, min_length=8)
    
    class Meta:
        model = User
        fields = [
            'id', 'email', 'name', 'role', 'church', 'church_name', 'church_details',
            'is_active', 'must_change_password', 'created_at',
            'last_login', 'password'
        ]
        # `church` is always assigned server-side (see create()); accepting it
        # from the client let a user move themselves into another church.
        read_only_fields = ['id', 'church', 'created_at', 'last_login']
        extra_kwargs = {
            'password': {'write_only': True}
        }

    def validate_role(self, value):
        """Only superadmins may grant superadmin; church admins may grant admin/member."""
        request = self.context.get('request')
        requester = getattr(request, 'user', None)
        if requester is None or not requester.is_authenticated:
            raise serializers.ValidationError('Not allowed to set a role.')
        if requester.is_superadmin:
            return value
        if requester.is_church_admin and value in CHURCH_ADMIN_ASSIGNABLE_ROLES:
            return value
        raise serializers.ValidationError('You are not allowed to assign this role.')

    def get_church_details(self, obj):
        """Get church details if exists."""
        if obj.church:
            return ChurchBasicSerializer(obj.church).data
        return None
    
    def validate_email(self, value):
        """Validate email uniqueness within the current tenant schema."""
        # In Django-tenants, each tenant has its own schema
        # So we only check uniqueness within the current tenant's users
        # Note: The database unique constraint on email is per-schema, so this
        # validation is mainly for providing a better error message
        user = self.instance  # Existing user if updating
        request = self.context.get('request')
        
        if request and request.user:
            # Get the current tenant's church
            church = request.user.church
            
            # In Django-tenants, when we're in a tenant schema, User.objects
            # already queries only that tenant's users. So we just check
            # if email exists in the current tenant schema.
            queryset = User.objects.filter(email=value)
            
            # If updating, exclude current user
            if user:
                queryset = queryset.exclude(id=user.id)
            
            # Since we're in a tenant schema, all users in this queryset
            # are already in the current tenant. We don't need to filter by church
            # because the schema isolation handles that.
            if queryset.exists():
                existing_user = queryset.first()
                raise serializers.ValidationError(
                    f"A user with this email already exists in this church. "
                    f"(Existing user: {existing_user.name})"
                )
        
        return value
    
    def create(self, validated_data):
        """Create user with password handling."""
        password = validated_data.pop('password', None)
        request = self.context.get('request')
        
        # Ensure church is set to current tenant's church
        # This prevents data inconsistency where user exists in tenant schema
        # but church field points to wrong church
        if request and request.user and request.user.church:
            validated_data['church'] = request.user.church
        
        user = User.objects.create(**validated_data)
        
        if password:
            user.set_password(password)
            user.save()
        
        return user
    
    def update(self, instance, validated_data):
        """Update user with password handling."""
        password = validated_data.pop('password', None)
        
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        
        if password:
            instance.set_password(password)
        
        instance.save()
        return instance


class RegisterSerializer(serializers.ModelSerializer):
    """User registration serializer."""
    
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True)
    
    class Meta:
        model = User
        fields = ['email', 'name', 'password', 'password_confirm']
    
    def validate(self, attrs):
        """Validate password match."""
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({
                'password': 'Passwords do not match.'
            })
        return attrs
    
    def create(self, validated_data):
        """Create user."""
        validated_data.pop('password_confirm')
        user = User.objects.create_user(**validated_data)
        return user


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Custom JWT token serializer with user data."""
    
    def validate(self, attrs):
        """Add user data to token response."""
        data = super().validate(attrs)
        
        # Add user data
        data['user'] = UserSerializer(self.user).data
        
        return data


class ChangePasswordSerializer(serializers.Serializer):
    """Change password serializer."""
    
    current_password = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True, min_length=8)
    
    def validate_new_password(self, value):
        """Validate password strength."""
        # Add password strength validation here
        if len(value) < 8:
            raise serializers.ValidationError(
                'Password must be at least 8 characters long.'
            )
        return value


class ForgotPasswordSerializer(serializers.Serializer):
    """Forgot password serializer."""
    
    email = serializers.EmailField(required=True)


class ResetPasswordSerializer(serializers.Serializer):
    """Reset password serializer."""
    
    token = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True, min_length=8)


class ChurchRegistrationSerializer(serializers.Serializer):
    """Church registration serializer."""
    
    # Admin user fields
    name = serializers.CharField(required=True, max_length=255)
    email = serializers.EmailField(required=True)
    password = serializers.CharField(required=True, min_length=8, write_only=True)
    password_confirm = serializers.CharField(required=True, write_only=True)
    
    # Church fields
    church_name = serializers.CharField(required=True, max_length=255)
    subdomain = serializers.CharField(required=True, max_length=100)
    denomination = serializers.CharField(required=False, allow_blank=True, default='', max_length=100)
    phone = serializers.CharField(required=False, allow_blank=True, default='', max_length=20)
    features = serializers.JSONField(required=False, default=dict)

    def validate_email(self, value):
        # Users are stored once for the whole platform, so an email belongs to one account.
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('This email already has a Flocktend account. Sign in instead.')
        return value

    def validate_subdomain(self, value):
        from apps.churches.models import Church
        from apps.churches.setup_rules import normalize_subdomain, subdomain_problem

        subdomain = normalize_subdomain(value)
        problem = subdomain_problem(subdomain)
        if problem:
            raise serializers.ValidationError(problem)
        if Church.objects.filter(subdomain=subdomain).exists():
            raise serializers.ValidationError('This address is already taken. Please choose another.')
        return subdomain

    def validate_features(self, value):
        from apps.churches.setup_rules import clean_modules

        if not isinstance(value, dict):
            raise serializers.ValidationError('Features must be an object.')
        if 'modules' in value:
            try:
                value = {**value, 'modules': clean_modules(value['modules'])}
            except ValueError as error:
                raise serializers.ValidationError(str(error))
        return value

    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({'password_confirm': 'Passwords do not match.'})
        return attrs

