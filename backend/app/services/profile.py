from app.models import User
from app.schemas.auth import Profile


def profile(user: User) -> Profile:
    return Profile(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        locale=user.locale,
        theme=user.theme,
        units=user.units,
        email_verified=user.email_verified_at is not None,
        age_confirmed=user.age_confirmed_at is not None,
        has_password=user.password_hash is not None,
        providers=sorted(account.provider for account in user.oauth_accounts),
        created_at=user.created_at,
    )
