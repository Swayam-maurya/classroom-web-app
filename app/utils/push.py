import json
import os
from pywebpush import webpush, WebPushException
from threading import Thread
from app import db
from app.models import PushSubscription
import traceback

def send_web_push(subscription_info, title, body, url):
    """Sends a single web push via Google/Apple servers."""
    try:
        webpush(
            subscription_info=subscription_info,
            data=json.dumps({
                "title": title,
                "body": body,
                "url": url,
                "icon": "/static/icons/icon-192x192.png",
                "badge": "/static/icons/icon-192x192.png"
            }),
            vapid_private_key=os.getenv('VAPID_PRIVATE_KEY'),
            vapid_claims={"sub": os.getenv('VAPID_CLAIM_EMAIL')}
        )
    except WebPushException as ex:
        # If the user revoked permission or uninstalled the PWA, delete their broken token
        if ex.response and ex.response.status_code == 410:
            return "expired"
        print(f"Push failed: {repr(ex)}")
    return None

def trigger_group_notification_async(group_id, sender_name, message_preview, app_context):
    """Background thread to send pushes to all group members."""
    with app_context:
        try:
            from app.models import Group, PushSubscription
            group = Group.query.get(group_id)
            
            # Get all users in this group (except the sender)
            member_ids = [m.id for m in group.members if m.full_name != sender_name]
            subscriptions = PushSubscription.query.filter(PushSubscription.user_id.in_(member_ids)).all()
            
            expired_subs = []
            for sub in subscriptions:
                sub_info = {
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth}
                }
                
                result = send_web_push(
                    sub_info, 
                    title=f"New message in {group.name}", 
                    body=f"{sender_name}: {message_preview}",
                    url=f"/chat/group/{group.id}"
                )
                if result == "expired":
                    expired_subs.append(sub)
                    
            for bad_sub in expired_subs:
                db.session.delete(bad_sub)
            if expired_subs:
                db.session.commit()
                
        except Exception as e:
            print(f"Chat Push Background Error: {e}")
            traceback.print_exc()

def notify_group_members(group_id, sender_name, message_preview):
    """Helper to safely kick off the background thread."""
    from flask import current_app
    app_context = current_app.app_context()
    Thread(target=trigger_group_notification_async, args=(group_id, sender_name, message_preview, app_context)).start()

def trigger_classroom_notification_async(branch, year, title, body, url, app_context, sender_id):
    """Background thread to send pushes to a whole classroom (branch + year)"""
    with app_context:
        try:
            from app.models import User, PushSubscription
            from app import db
            
            query = User.query.filter(User.id != sender_id)
            if branch:
                query = query.filter(User.branch == branch)
            if year:
                query = query.filter(User.year == year)
                
            user_ids = [u.id for u in query.all()]
            
            if not user_ids:
                print("No users found to notify for this note.")
                return
                
            subscriptions = PushSubscription.query.filter(PushSubscription.user_id.in_(user_ids)).all()
            
            expired_subs = []
            for sub in subscriptions:
                sub_info = {
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth}
                }
                
                result = send_web_push(sub_info, title=title, body=body, url=url)
                if result == "expired":
                    expired_subs.append(sub)
                    
            for bad_sub in expired_subs:
                db.session.delete(bad_sub)
            if expired_subs:
                db.session.commit()
                
        except Exception as e:
            print(f"Notes Push Background Error: {e}")
            traceback.print_exc()

def notify_classroom(branch, year, title, body, url, sender_id):
    """Helper to safely kick off the classroom background thread."""
    from flask import current_app
    app_context = current_app.app_context()
    from threading import Thread
    Thread(target=trigger_classroom_notification_async, args=(branch, year, title, body, url, app_context, sender_id)).start()