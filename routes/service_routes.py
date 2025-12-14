from flask import Blueprint, current_app, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from models.models import Notification, ServiceProvider, ServiceRequest, Appointment, Review, User
from extensions import db
from sqlalchemy import func, extract
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
import os
from flask_wtf.csrf import validate_csrf, CSRFError
from routes.forms import ProfileForm




service_provider_bp = Blueprint('service_provider', __name__, url_prefix='/service_provider')

@service_provider_bp.route('/dashboard')
@login_required
def dashboard():
    # Get service provider profile
    provider = ServiceProvider.query.filter_by(user_id=current_user.id).first()
    
    if not provider:
        flash('Please complete your service provider profile first.', 'warning')
        return redirect(url_for('service_provider.profile'))
    
    # Get counts
    pending_requests_count = ServiceRequest.query.filter_by(
        service_provider_id=provider.id, 
        status='pending'
    ).count()
    
    # Get unread notifications count
    unread_notifications_count = Notification.query.filter_by(
        service_provider_id=provider.id,
        read=False
    ).count()

    completed_jobs_count = ServiceRequest.query.filter_by(
        service_provider_id=provider.id, 
        status='completed'
    ).count()
    
    # Get notifications for this service provider (latest 5)
    notifications = Notification.query.filter_by(
        service_provider_id=provider.id
    ).order_by(Notification.created_at.desc()).limit(5).all()

    # Count unread notifications
    unread_notifications_count = Notification.query.filter_by(
        service_provider_id=provider.id,
        read=False
    ).count()

    # Get monthly earnings
    current_month = datetime.now().month
    current_year = datetime.now().year
    monthly_earnings = db.session.query(
        func.sum(ServiceRequest.amount)
    ).filter(
        ServiceRequest.service_provider_id == provider.id,
        ServiceRequest.status == 'completed',
        extract('month', ServiceRequest.completed_at) == current_month,
        extract('year', ServiceRequest.completed_at) == current_year
    ).scalar() or 0
    
    # Get average rating
    average_rating = db.session.query(
        func.avg(Review.rating)
    ).filter_by(service_provider_id=provider.id).scalar() or 0
    
    # Get recent requests
    recent_requests = ServiceRequest.query.filter_by(
        service_provider_id=provider.id
    ).order_by(ServiceRequest.created_at.desc()).limit(5).all()
    
    # Get upcoming appointments
    upcoming_appointments = Appointment.query.filter(
        Appointment.service_provider_id == provider.id,
        Appointment.date >= datetime.now()
    ).order_by(Appointment.date).limit(5).all()
    
    # Get recent reviews
    recent_reviews = Review.query.filter_by(
        service_provider_id=provider.id
    ).order_by(Review.created_at.desc()).limit(3).all()
    
    # Get earnings data for chart
    earnings_labels = []
    earnings_data = []
    
    # Get data for the last 30 days
    for i in range(30, 0, -1):
        date = datetime.now() - timedelta(days=i)
        earnings_labels.append(date.strftime('%b %d'))
        
        daily_earnings = db.session.query(
            func.sum(ServiceRequest.amount)
        ).filter(
            ServiceRequest.service_provider_id == provider.id,
            ServiceRequest.status == 'completed',
            func.date(ServiceRequest.completed_at) == date.date()
        ).scalar() or 0
        
        earnings_data.append(float(daily_earnings))
    
    
    # Get notifications (placeholder - in a real app, this would come from a notifications table)
    notifications = []
    
    return render_template(
        'service_provider_dashboard.html',
         provider=provider,
        pending_requests_count=pending_requests_count,
        completed_jobs_count=completed_jobs_count,
        monthly_earnings=monthly_earnings,
        average_rating=average_rating,
        recent_requests=recent_requests,
        upcoming_appointments=upcoming_appointments,
        recent_reviews=recent_reviews,
        earnings_labels=earnings_labels,
        earnings_data=earnings_data,
        notifications=notifications,
        unread_notifications_count=unread_notifications_count
    )



@service_provider_bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    form = ProfileForm()
    provider = ServiceProvider.query.filter_by(user_id=current_user.id).first()

    if not provider:
        provider = ServiceProvider(
            user_id=current_user.id,
            name=current_user.name or "Unnamed Provider",
            phone=current_user.phone_number or "Not provided",
            service="Not specified",
            description="No description",
            service_type="General Services",
            location="Not specified",
            available=True
        )
        db.session.add(provider)
        db.session.commit()

    # Handle POST
    if form.validate_on_submit():
        provider.name = form.name.data
        provider.phone = form.phone.data
        provider.service = form.service.data
        provider.description = form.description.data
        provider.service_type = form.service_type.data
        provider.location = form.location.data
        provider.available = form.available.data
        provider.working_hours = form.working_hours.data

        try:
            db.session.commit()
            message = {"status": "success", "message": "Profile updated successfully."}
        except Exception as e:
            db.session.rollback()
            message = {"status": "error", "message": f"Error: {str(e)}"}

        # Return JSON if AJAX
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify(message)
        else:
            flash(message['message'], message['status'])
            return redirect(url_for('service_provider.profile'))

    # Pre-fill form
    if request.method == "GET":
        form.name.data = provider.name
        form.phone.data = provider.phone
        form.service.data = provider.service
        form.description.data = provider.description
        form.service_type.data = provider.service_type
        form.location.data = provider.location
        form.available.data = provider.available
        form.working_hours.data = provider.working_hours

    return render_template(
        'service_provider_profile.html',
        provider=provider,
        form=form,
        current_user=current_user
    )



@service_provider_bp.route('/change_password', methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        current_password = request.form.get('current_password')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')

        # Make sure all fields are filled
        if not current_password or not new_password or not confirm_password:
            flash("All password fields are required.", "danger")
            return redirect(url_for('service_provider.account_settings'))

        # Make sure the user has a stored password
        if not current_user.password_hash:
            flash("Your account has no password set. Please contact support.", "danger")
            return redirect(url_for('service_provider.account_settings'))

        # Verify current password
        if not check_password_hash(current_user.password_hash, current_password):
            flash("Current password is incorrect.", "danger")
            return redirect(url_for('service_provider.account_settings'))

        # Verify new passwords match
        if new_password != confirm_password:
            flash("New passwords do not match.", "danger")
            return redirect(url_for('service_provider.account_settings'))

        # Update password safely
        current_user.password_hash = generate_password_hash(new_password)
        db.session.commit()

        flash("Password updated successfully!", "success")
        return redirect(url_for('service_provider.account_settings'))

    # If GET, just show the settings page (or a change password form)
    return render_template("service_provider/change_password.html")


@service_provider_bp.route('/toggle_availability', methods=['POST'])
@login_required
def toggle_availability():
    try:
        # Toggle availability on the user directly
        if 'available' in request.get_json() or {}:
            current_user.available = bool(request.get_json()['available'])
        else:
            current_user.available = not current_user.available

        db.session.commit()
        return jsonify({'success': True, 'available': current_user.available})
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500


@service_provider_bp.route('/earnings_data')
@login_required
def earnings_data():
    period = request.args.get('period', 'month')
    provider = ServiceProvider.query.filter_by(user_id=current_user.id).first()
    
    if not provider:
        return jsonify({'labels': [], 'values': []})
    
    labels = []
    values = []
    
    if period == 'week':
        # Get data for the last 7 days
        for i in range(7, 0, -1):
            date = datetime.now() - timedelta(days=i)
            labels.append(date.strftime('%a'))
            
            daily_earnings = db.session.query(
                func.sum(ServiceRequest.amount)
            ).filter(
                ServiceRequest.service_provider_id == provider.id,
                ServiceRequest.status == 'completed',
                func.date(ServiceRequest.completed_at) == date.date()
            ).scalar() or 0
            
            values.append(float(daily_earnings))
    
    elif period == 'month':
        # Get data for the last 30 days
        for i in range(30, 0, -1):
            date = datetime.now() - timedelta(days=i)
            labels.append(date.strftime('%b %d'))
            
            daily_earnings = db.session.query(
                func.sum(ServiceRequest.amount)
            ).filter(
                ServiceRequest.service_provider_id == provider.id,
                ServiceRequest.status == 'completed',
                func.date(ServiceRequest.completed_at) == date.date()
            ).scalar() or 0
            
            values.append(float(daily_earnings))
    
    elif period == 'year':
        # Get data for the last 12 months
        for i in range(12, 0, -1):
            date = datetime.now() - timedelta(days=30*i)
            labels.append(date.strftime('%b %Y'))
            
            monthly_earnings = db.session.query(
                func.sum(ServiceRequest.amount)
            ).filter(
                ServiceRequest.service_provider_id == provider.id,
                ServiceRequest.status == 'completed',
                extract('month', ServiceRequest.completed_at) == date.month,
                extract('year', ServiceRequest.completed_at) == date.year
            ).scalar() or 0
            
            values.append(float(monthly_earnings))
    
    return jsonify({'labels': labels, 'values': values})

# Additional routes for other dashboard pages would go here
@service_provider_bp.route('/requests')
@login_required
def requests():
    # Implementation for service requests page
    return render_template('service_provider_requests.html')

@service_provider_bp.route('/schedule')
@login_required
def schedule():
    # Implementation for schedule page
    return render_template('service_provider_schedule.html')

@service_provider_bp.route('/earnings')
@login_required
def earnings():
    # Implementation for earnings page
    return render_template('service_provider_earnings.html')

@service_provider_bp.route('/reviews')
@login_required
def reviews():
    # Implementation for reviews page
    return render_template('service_provider_reviews.html')

# Main Settings (hub page with all setting options)
@service_provider_bp.route("/settings")
@login_required
def settings():
    return render_template("service_provider/settings.html")

# Account Settings (detailed page for account updates)
@service_provider_bp.route("/account_settings")
@login_required
def account_settings():
    return render_template("service_provider/account_settings.html")




# Privacy Settings
@service_provider_bp.route("/privacy_settings")
@login_required
def privacy_settings():
    return render_template("service_provider/privacy_settings.html")

# Security Settings
@service_provider_bp.route("/security_settings")
@login_required
def security_settings():
    return render_template("service_provider/security_settings.html")

# Connected Accounts
@service_provider_bp.route("/connected_accounts")
@login_required
def connected_accounts():
    return render_template("service_provider/connected_accounts.html")

# Preferences
@service_provider_bp.route("/preferences")
@login_required
def preferences():
    return render_template("service_provider/preferences.html")

# Two-Factor Authentication Settings
@service_provider_bp.route("/two_factor")
@login_required
def two_factor():
    return render_template("service_provider/two_factor.html")

# Download account data (privacy/GDPR export)
@service_provider_bp.route("/download_data")
@login_required
def download_data():
    # In real apps, you might generate a ZIP or JSON export of user data
    return render_template("service_provider/download_data.html")

# Delete Account
@service_provider_bp.route("/delete_account", methods=["GET", "POST"])
@login_required
def delete_account():
    if request.method == "POST":
        # ⚠️ Example: Permanently delete the current user's account
        # You may want to add a confirmation step before this
        user = current_user
        db.session.delete(user)
        db.session.commit()
        flash("Your account has been deleted successfully.", "success")
        return redirect(url_for("main.index"))  # redirect to homepage after deletion

    return render_template("service_provider/delete_account.html")

@service_provider_bp.route('/browse_jobs')
@login_required
def browse_jobs():
    # load jobs from DB
    jobs = Job.query.all() # pyright: ignore[reportUndefinedVariable]
    return render_template("service_provider/browse_jobs.html", jobs=jobs)

@service_provider_bp.route('/notifications')
@login_required
def notifications():
    """
    Display notifications for the current service provider.
    """
    # Get the service provider profile
    provider = ServiceProvider.query.filter_by(user_id=current_user.id).first()
    if not provider:
        flash("Please complete your service provider profile first.", "warning")
        return redirect(url_for('service_provider.profile'))

    # Fetch notifications for this provider
    notifications = Notification.query.filter_by(
        service_provider_id=provider.id
    ).order_by(Notification.created_at.desc()).all()

    return render_template(
        'service_provider/notifications.html',
        notifications=notifications
    )


@service_provider_bp.route('/notifications/mark_read', methods=['POST'])
@login_required
def mark_notifications_read():
    # Validate CSRF token from header
    token = request.headers.get('X-CSRFToken')
    try:
        validate_csrf(token)
    except CSRFError:
        return jsonify({'success': False, 'error': 'CSRF token invalid'}), 400

    try:
        provider = ServiceProvider.query.filter_by(user_id=current_user.id).first()
        if not provider:
            return jsonify({'success': False, 'message': 'No provider found'}), 404

        # Update unread notifications
        updated_count = Notification.query.filter_by(
            service_provider_id=provider.id,
            read=False
        ).update({ 'read': True, 'read_at': datetime.now() })

        db.session.commit()
        return jsonify({'success': True, 'updated': updated_count})

    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500

@service_provider_bp.route('/notification-settings', methods=['GET', 'POST'])
def notification_settings():
    if request.method == 'POST':
        # Example settings you might save
        email_notifications = request.form.get('email_notifications') == 'on'
        sms_notifications = request.form.get('sms_notifications') == 'on'
        push_notifications = request.form.get('push_notifications') == 'on'

        # TODO: Save these to the database for the logged-in user
        # Example:
        # current_user.email_notifications = email_notifications
        # current_user.sms_notifications = sms_notifications
        # db.session.commit()

        flash("Notification settings updated!", "success")
        return redirect(url_for('service_provider.notification_settings'))

    return render_template('service_provider/notification_settings.html')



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






@service_provider_bp.route('/add_skill', methods=['POST'])
@login_required
def add_skill():
    skill_name = request.form.get('skill')
    if not skill_name:
        flash("Please enter a skill", "danger")
        return redirect(url_for('service_provider.profile'))

    # Assume provider is already linked to current_user
    provider = ServiceProvider.query.filter_by(user_id=current_user.id).first()
    if not provider:
        flash("Please complete your profile first", "warning")
        return redirect(url_for('service_provider.profile'))

    # For simplicity, store skills as a comma-separated string
    if provider.skills:
        provider.skills += f", {skill_name}"
    else:
        provider.skills = skill_name

    db.session.commit()
    flash("Skill added successfully!", "success")
    return redirect(url_for('service_provider.profile'))

@service_provider_bp.route('/add_portfolio_item', methods=['POST'])
@login_required
def add_portfolio_item():
    # Get the uploaded file
    file = request.files.get('portfolio_file')
    title = request.form.get('title')

    if not file or not title:
        flash("Please provide a title and a file", "danger")
        return redirect(url_for('service_provider.profile'))

    # Save file
    filename = secure_filename(file.filename)
    upload_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
    file.save(upload_path)

    # Link to service provider
    provider = ServiceProvider.query.filter_by(user_id=current_user.id).first()
    if not provider:
        flash("Please complete your profile first", "warning")
        return redirect(url_for('service_provider.profile'))

    # Save portfolio item in DB (assuming you have a PortfolioItem model)
    portfolio_item = portfolio_item(
        service_provider_id=provider.id,
        title=title,
        file_path=filename
    )
    db.session.add(portfolio_item)
    db.session.commit()

    flash("Portfolio item added successfully!", "success")
    return redirect(url_for('service_provider.profile'))


@service_provider_bp.route('/sp_toggle_availability', methods=['POST'])
@login_required
def sp_toggle_availability():
    data = request.get_json()
    available = data.get('available')

    service_provider = ServiceProvider.query.filter_by(user_id=current_user.id).first()

    if not service_provider:
        return jsonify({'success': False, 'message': 'Service provider not found'}), 404

    service_provider.available = available
    db.session.commit()

    return jsonify({'success': True, 'available': available})
