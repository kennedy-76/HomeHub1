from flask_login import current_user
from models.models import Notification, ServiceProvider
from routes.service_routes import service_provider_bp

@service_provider_bp.app_context_processor
def inject_unread_notifications():
    if current_user.is_authenticated:
        provider = ServiceProvider.query.filter_by(user_id=current_user.id).first()
        if provider:
            unread_count = Notification.query.filter_by(
                service_provider_id=provider.id,
                read=False
            ).count()
            return {'unread_notifications_count': unread_count}

    return {'unread_notifications_count': 0}
