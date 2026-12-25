# a_users/viewspy

import os, uuid
import random
import time
import requests
from threading import Thread

from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import get_user_model, logout, login
from django.contrib.auth.decorators import login_required
from django.urls import reverse
from django.http import HttpResponse
from django.db.models import Count
from django.core.validators import validate_email
from django.core.cache import cache
from django.contrib import messages
from django.views.decorators.csrf import csrf_protect

from allauth.account.models import EmailAddress
from allauth.account.forms import SignupForm
from allauth.account.utils import perform_login

from .forms import ProfileForm, EmailForm, BirthdayForm

from django.conf import settings
from django.http import Http404
from django.db import connections, OperationalError, ProgrammingError

from django.core.files.storage import default_storage
from django.core.files.base import ContentFile

from django.core.exceptions import PermissionDenied  # add this import at the top

User = get_user_model()


# ============================================================================
# OTP Email Functions
# ============================================================================

def get_otp_email_content(code):
    """Generate HTML and plain text email content for OTP verification"""
    
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>ยืนยันอีเมลของคุณ</title>
        <style>
            body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; line-height: 1.6; color: #1a1a1a; background-color: #f5f5f5; margin: 0; padding: 20px; }}
            .container {{ max-width: 560px; margin: 0 auto; background-color: #ffffff; border-radius: 16px; overflow: hidden; box-shadow: 0 4px 12px rgba(0,0,0,0.08); }}
            .header {{ background: linear-gradient(135deg, #EC4899, #8B5CF6); padding: 32px 24px; text-align: center; }}
            .header h1 {{ color: white; margin: 0; font-size: 22px; font-weight: 600; }}
            .content {{ padding: 32px 28px; }}
            .otp-container {{ background: #f8fafc; border-radius: 12px; padding: 20px; text-align: center; margin: 24px 0; border: 2px dashed #e2e8f0; }}
            .otp-code {{ font-size: 36px; font-weight: 700; letter-spacing: 10px; color: #EC4899; font-family: 'Courier New', monospace; }}
            .info {{ color: #64748b; font-size: 14px; text-align: center; margin: 16px 0; }}
            .warning {{ background: #fef3c7; border-left: 4px solid #f59e0b; padding: 12px 16px; border-radius: 8px; font-size: 14px; color: #92400e; margin: 20px 0; }}
            .footer {{ background: #f8fafc; padding: 20px 24px; text-align: center; color: #94a3b8; font-size: 12px; border-top: 1px solid #e2e8f0; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header"><h1>🔐 ยืนยันอีเมลของคุณ</h1></div>
            <div class="content">
                <p style="font-size: 18px; font-weight: 500; margin-bottom: 16px;">สวัสดี,</p>
                <p>คุณได้ลงทะเบียนใช้งาน KokKokKok กรุณากรอกรหัสยืนยันด้านล่าง:</p>
                <div class="otp-container"><div class="otp-code">{code}</div></div>
                <div class="info">⏱️ รหัสนี้จะหมดอายุใน <strong>5 นาที</strong></div>
                <div class="warning"><strong>⚠️ คำเตือน:</strong> อย่าแชร์รหัสนี้กับผู้อื่น</div>
                <p style="margin-top: 24px; color: #64748b; font-size: 14px;">หากคุณไม่ได้เป็นผู้ขอรหัสนี้ กรุณาเพิกเฉยต่ออีเมลนี้</p>
            </div>
            <div class="footer"><p>© 2026 KokKokKok. All rights reserved.</p></div>
        </div>
    </body>
    </html>
    """
    
    plain_text = f"""
    สวัสดี,

    คุณได้ลงทะเบียนใช้งาน KokKokKok กรุณาใช้รหัสยืนยันนี้:

    รหัส: {code}

    รหัสนี้จะหมดอายุใน 5 นาที

    หากคุณไม่ได้เป็นผู้ขอรหัสนี้ กรุณาเพิกเฉยต่ออีเมลนี้

    — ทีมงาน KokKokKok
    """
    
    return html_content, plain_text


def send_otp_email(email, code):
    """Send OTP using Resend API"""
    
    api_key = os.getenv('RESEND_API_KEY', '')
    
    if not api_key:
        print("❌ RESEND_API_KEY not set - email not sent")
        return False
    
    html_content, plain_text = get_otp_email_content(code)
    
    url = "https://api.resend.com/emails"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    data = {
        "from": "KokKokKok <noreply@mail.3kok.app>",
        "to": [email],
        "subject": "🔐 รหัสยืนยัน KokKokKok",
        "html": html_content,
        "text": plain_text,
    }
    
    try:
        response = requests.post(url, headers=headers, json=data, timeout=30)
        
        if response.status_code == 200:
            print(f"✅ Resend: Email sent to {email}")
            return True
        else:
            print(f"❌ Resend error: {response.status_code}")
            print(f"   Response: {response.text[:200]}")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f"❌ Resend request failed: {e}")
        return False


# ============================================================================
# Password Reset with OTP (using Resend API)
# ============================================================================

def send_password_reset_email(email, code):
    """Send password reset OTP email using Resend API"""
    
    api_key = os.getenv('RESEND_API_KEY', '')
    
    if not api_key:
        print("❌ RESEND_API_KEY not set")
        return False
    
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>เปลี่ยนรหัสผ่าน</title>
        <style>
            body {{ font-family: sans-serif; line-height: 1.6; }}
            .container {{ max-width: 560px; margin: 0 auto; padding: 20px; background: #f9f9f9; border-radius: 16px; }}
            .header {{ background: linear-gradient(135deg, #EC4899, #8B5CF6); padding: 20px; text-align: center; border-radius: 16px 16px 0 0; color: white; }}
            .otp-code {{ font-size: 36px; font-weight: bold; text-align: center; padding: 20px; background: white; border-radius: 8px; letter-spacing: 10px; color: #EC4899; }}
            .info {{ text-align: center; color: #666; margin: 16px 0; }}
            .warning {{ background: #fef3c7; border-left: 4px solid #f59e0b; padding: 12px 16px; border-radius: 8px; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header"><h1>🔐 เปลี่ยนรหัสผ่าน</h1></div>
            <div class="content">
                <p>สวัสดี,</p>
                <p>คุณได้ขอเปลี่ยนรหัสผ่านสำหรับบัญชี KokKokKok</p>
                <div class="otp-code">{code}</div>
                <div class="info">⏱️ รหัสนี้จะหมดอายุใน 5 นาที</div>
                <div class="warning"><strong>⚠️ คำเตือน:</strong> อย่าแชร์รหัสนี้กับผู้อื่น</div>
                <p>หากคุณไม่ได้เป็นผู้ขอรหัสนี้ กรุณาเพิกเฉยต่ออีเมลนี้</p>
            </div>
            <div class="footer"><p>© 2026 KokKokKok</p></div>
        </div>
    </body>
    </html>
    """
    
    plain_text = f"""
    สวัสดี,

    คุณได้ขอเปลี่ยนรหัสผ่านสำหรับบัญชี KokKokKok

    รหัสยืนยัน: {code}

    รหัสนี้จะหมดอายุใน 5 นาที

    หากคุณไม่ได้เป็นผู้ขอรหัสนี้ กรุณาเพิกเฉยต่ออีเมลนี้

    — ทีมงาน KokKokKok
    """
    
    url = "https://api.resend.com/emails"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    data = {
        "from": "KokKokKok <noreply@mail.3kok.app>",
        "to": [email],
        "subject": "🔐 รหัสยืนยันเปลี่ยนรหัสผ่าน KokKokKok",
        "html": html_content,
        "text": plain_text,
    }
    
    try:
        response = requests.post(url, headers=headers, json=data, timeout=30)
        if response.status_code == 200:
            print(f"✅ Password reset email sent to {email}")
            return True
        else:
            print(f"❌ Password reset error: {response.status_code}")
            print(f"   Response: {response.text[:200]}")
            return False
    except requests.exceptions.RequestException as e:
        print(f"❌ Password reset failed: {e}")
        return False


def password_reset_request(request):
    """Request password reset OTP"""
    
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        
        if not email:
            messages.error(request, '⚠️ กรุณากรอกอีเมล')
            return render(request, 'a_users/password_reset_request.html')
        
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            messages.error(request, '⚠️ ไม่พบอีเมลนี้ในระบบ')
            return render(request, 'a_users/password_reset_request.html')
        
        # Rate limiting
        rate_key = f"password_reset_rate_{email}"
        if cache.get(rate_key):
            messages.error(request, '⚠️ กรุณารอ 60 วินาทีก่อนขอรหัสใหม่')
            return render(request, 'a_users/password_reset_request.html')
        
        # Generate OTP
        code = str(random.randint(100000, 999999))
        cache.set(f"password_reset_{email}", code, timeout=300)
        cache.set(f"password_reset_attempts_{email}", 0, timeout=300)
        cache.set(rate_key, True, 60)
        
        # Send OTP using Resend API
        Thread(target=send_password_reset_email, args=(email, code)).start()
        
        # Store user ID in session
        request.session['reset_user_id'] = user.id
        
        messages.success(request, '✅ ส่งรหัสยืนยันไปยังอีเมลของคุณแล้ว')
        return redirect('a_users:password_reset_verify')
    
    return render(request, 'a_users/password_reset_request.html')


def password_reset_verify(request):
    """Verify OTP and reset password"""
    
    user_id = request.session.get('reset_user_id')
    if not user_id:
        messages.error(request, '⚠️ กรุณาขอรหัสยืนยันใหม่')
        return redirect('a_users:password_reset_request')
    
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        messages.error(request, '⚠️ ไม่พบผู้ใช้')
        return redirect('a_users:password_reset_request')
    
    if request.method == 'POST':
        entered_code = request.POST.get('code', '').strip()
        new_password = request.POST.get('new_password', '')
        confirm_password = request.POST.get('confirm_password', '')
        
        if not new_password or len(new_password) < 6:
            messages.error(request, '⚠️ รหัสผ่านต้องมีความยาวอย่างน้อย 6 ตัวอักษร')
            return render(request, 'a_users/password_reset_verify.html')
        
        if new_password != confirm_password:
            messages.error(request, '⚠️ รหัสผ่านไม่ตรงกัน')
            return render(request, 'a_users/password_reset_verify.html')
        
        email = user.email
        stored_code = cache.get(f"password_reset_{email}")
        attempts = cache.get(f"password_reset_attempts_{email}", 0)
        
        if not stored_code:
            messages.error(request, '⚠️ รหัสหมดอายุหรือไม่ถูกต้อง')
            return redirect('a_users:password_reset_request')
        
        if attempts >= 3:
            messages.error(request, '⚠️ ผิดพลาดเกิน 3 ครั้ง')
            cache.delete(f"password_reset_{email}")
            return redirect('a_users:password_reset_request')
        
        if stored_code != entered_code:
            cache.set(f"password_reset_attempts_{email}", attempts + 1, timeout=300)
            remaining = 3 - (attempts + 1)
            messages.error(request, f'⚠️ รหัสไม่ถูกต้อง เหลือโอกาส {remaining} ครั้ง')
            return render(request, 'a_users/password_reset_verify.html')
        
        user.set_password(new_password)
        user.save()
        
        cache.delete(f"password_reset_{email}")
        cache.delete(f"password_reset_attempts_{email}")
        del request.session['reset_user_id']
        
        messages.success(request, '✅ เปลี่ยนรหัสผ่านสำเร็จ! กรุณาเข้าสู่ระบบ')
        return redirect('account_login')
    
    return render(request, 'a_users/password_reset_verify.html')


# ============================================================================
# OTP Verification View
# ============================================================================

def verification_code(request):
    """Send OTP via HTMX request"""
    email = request.GET.get("email")
    
    if not email:
        return HttpResponse('<p class="text-rose-500 text-sm">⚠️ กรุณากรอกอีเมล</p>')
    
    # Rate limiting: 1 request per 60 seconds
    rate_key = f"otp_rate_{email}"
    if cache.get(rate_key):
        return HttpResponse('<p class="text-rose-500 text-sm">⚠️ กรุณารอ 60 วินาทีก่อนขอรหัสใหม่</p>')
    
    # Validate email format
    try:
        validate_email(email)
    except:
        return HttpResponse('<p class="text-rose-500 text-sm">⚠️ อีเมลไม่ถูกต้อง</p>')
    
    # Check if email already registered
    if User.objects.filter(email=email).exists():
        return HttpResponse('<p class="text-rose-500 text-sm">⚠️ อีเมลนี้ถูกใช้งานแล้ว</p>')
    
    # Generate and store OTP
    code = str(random.randint(100000, 999999))
    cache.set(f"verification_code_{email}", code, timeout=300)  # 5 minutes
    cache.set(f"otp_attempts_{email}", 0, timeout=300)
    cache.set(rate_key, True, 60)  # Rate limit: 60 seconds
    
    # Send email using Resend API (non-blocking)
    Thread(target=send_otp_email, args=(email, code)).start()
    
    return HttpResponse("""
        <div class="text-emerald-600 text-sm flex items-center gap-2">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"/>
            </svg>
            <span>✅ ส่งรหัสเรียบร้อย! ตรวจสอบอีเมล</span>
        </div>
    """)


# ============================================================================
# Custom Signup with OTP Verification
# ============================================================================

@csrf_protect
def signup_otp_view(request):
    """Function-based signup with OTP verification"""
    
    if request.user.is_authenticated:
        return redirect('/')
    
    if request.method == 'POST':
        form = SignupForm(request.POST)
        
        if form.is_valid():
            email = form.cleaned_data.get('email')
            entered_code = request.POST.get('code', '').strip()
            
            # Validate OTP
            if not entered_code:
                messages.error(request, '⚠️ กรุณากรอกรหัสยืนยันที่ส่งไปทางอีเมล')
                return render(request, 'account/signup.html', {'form': form})
            
            stored_code = cache.get(f"verification_code_{email}")
            attempts = cache.get(f"otp_attempts_{email}", 0)
            
            if not stored_code:
                messages.error(request, '⚠️ รหัสหมดอายุหรือไม่ถูกต้อง กรุณาขอรหัสใหม่')
                return render(request, 'account/signup.html', {'form': form})
            
            if attempts >= 3:
                messages.error(request, '⚠️ ผิดพลาดเกิน 3 ครั้ง กรุณาขอรหัสใหม่')
                cache.delete(f"verification_code_{email}")
                return render(request, 'account/signup.html', {'form': form})
            
            if stored_code != entered_code:
                cache.set(f"otp_attempts_{email}", attempts + 1, timeout=300)
                remaining = 3 - (attempts + 1)
                messages.error(request, f'⚠️ รหัสไม่ถูกต้อง เหลือโอกาส {remaining} ครั้ง')
                return render(request, 'account/signup.html', {'form': form})
            
            # OTP verified - create user
            user = form.save(request)
            user.is_active = True
            user.save()
            
            # Clean up cache
            cache.delete(f"verification_code_{email}")
            cache.delete(f"otp_attempts_{email}")
            
            # Log the user in
            perform_login(request, user, 'django.contrib.auth.backends.ModelBackend')
            
            messages.success(request, '🎉 ลงทะเบียนสำเร็จ! ยินดีต้อนรับสู่ KokKokKok')
            
            next_url = request.GET.get('next', '/')
            if not next_url:
                next_url = '/'
            return redirect(next_url)
    else:
        form = SignupForm()
    
    return render(request, 'account/signup.html', {'form': form})


# ============================================================================
# Other Views
# ============================================================================

def index_view(request):
    if request.user.is_authenticated:
        return redirect('home')
    return render(request, 'a_users/index.html')


@login_required
def profile_view(request, username=None):
    if not username:
        return redirect('profile', request.user.username)

    profile_user = User.objects.filter(username=username).first()
    if profile_user is None:
        return _user_not_found(request, username)

    if request.GET.get('link'):
        urlpath = reverse('profile', kwargs={'username': username})
        return render(request, 'a_users/partials/_profile_link.html', {"urlpath": urlpath})

    if request.GET.get("following"):
        accounts = User.objects.filter(is_followed__follower=profile_user)
        return render(request, 'a_users/partials/_profile_following.html', {'accounts': accounts})

    if request.GET.get("followers"):
        accounts = User.objects.filter(is_follower__following=profile_user)
        return render(request, 'a_users/partials/_profile_following.html', {'accounts': accounts, 'followers': True})

    if request.GET.get('reposted'):
        profile_reposts = profile_user.repostedposts.order_by('-repost__created_at')
        return render(request, 'a_users/partials/_profile_posts_reposted.html', {'profile_reposts': profile_reposts})

    if request.GET.get('liked'):
        profile_posts_liked = profile_user.likedposts.all().order_by('-likedpost__created_at')
        return render(request, 'a_users/partials/_profile_posts_liked.html', {'profile_posts_liked': profile_posts_liked})

    if request.GET.get('bookmarked'):
        profile_posts_bookmarked = request.user.bookmarkedposts.all().order_by('-bookmarkedpost__created_at')
        return render(request, 'a_users/partials/_profile_posts_bookmarked.html', {'profile_posts_bookmarked': profile_posts_bookmarked})

    sort_order = request.GET.get('sort', '')
    if sort_order == 'oldest':
        profile_posts = profile_user.posts.order_by('created_at')
    elif sort_order == 'popular':
        profile_posts = profile_user.posts.annotate(num_likes=Count('likes')).order_by('-num_likes', '-created_at')
    else:
        profile_posts = profile_user.posts.order_by('-created_at')

    profile_user_likes = profile_user.posts.aggregate(total_likes=Count('likes'))['total_likes']

    # ── Bonus blocks for the profile page (PR / CR / RT) ──
    bonus_error = None
    bonuses = _empty_bonuses()
    try:
        from a_users.services.bonuses import all_bonuses
        alias = _secondary_alias()
        with connections[alias].cursor() as cur:
            bonus_key = profile_user.username
            email = profile_user.email or ""
            cur.execute(
                """
                SELECT user_id FROM users
                WHERE LOWER(user_id) = LOWER(%s)
                   OR (LOWER(email) = LOWER(%s) AND %s <> '')
                LIMIT 1
                """,
                [bonus_key, email, email],
            )
            row = cur.fetchone()
            if row and row[0]:
                bonus_key = row[0]
            bonuses = all_bonuses(cur, bonus_key)
    except Exception as e:
        import logging, traceback
        logging.getLogger(__name__).error(
            "profile bonus error: %s\n%s", e, traceback.format_exc()
        )
        bonus_error = str(e)

    context = {
        'page': 'Profile',
        'profile_user': profile_user,
        'profile_user_likes': profile_user_likes,
        'profile_posts': profile_posts,
        'pr_bonus': bonuses["pr"],
        'caring_bonus': bonuses["cr"],
        'return_bonus': bonuses["rt"],
        'grand_bonus': bonuses["grand"],
        'bonus_error': bonus_error,
    }

    if request.GET.get('sort'):
        return render(request, 'a_users/partials/_profile_posts.html', context)

    if request.htmx:
        return render(request, 'a_users/partials/_profile.html', context)
    return render(request, 'a_users/profile.html', context)

@login_required
def profile_edit(request):
    form = ProfileForm(instance=request.user)
    
    if request.method == 'POST':
        form = ProfileForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            return redirect('profile', request.user.username)
    
    if request.htmx:
        return render(request, "a_users/partials/_profile_edit.html", {'form': form})
    return redirect('profile', request.user.username)


@login_required
def settings_view(request):
    form = EmailForm(instance=request.user)
    
    if request.GET.get('email'):
        return render(request, 'a_users/partials/_settings_email.html', {'form': form})
    
    if request.POST.get("email"):
        form = EmailForm(request.POST, instance=request.user)
        current_email = request.user.email
        
        if form.is_valid():
            new_email = form.cleaned_data['email']
            if new_email != current_email:
                form.save()
                email_obj = EmailAddress.objects.get(user=request.user, primary=True)
                email_obj.email = new_email
                email_obj.verified = False
                email_obj.save()
                return redirect('settings')
    
    if request.GET.get('verification'):
        return render(request, 'a_users/partials/_settings_verification.html')
    
    if request.POST.get("code"):
        code = request.POST.get('code').strip()
        email = request.user.email
        cached_code = cache.get(f"verification_code_{email}")
        if cached_code and cached_code == code:
            email_obj = EmailAddress.objects.get(user=request.user, primary=True)
            email_obj.verified = True
            email_obj.save()
            return redirect('settings')
    
    if request.GET.get('birthday'):
        birthdayform = BirthdayForm(instance=request.user)
        return render(request, 'a_users/partials/_settings_birthday.html', {'form': birthdayform})
    
    if request.POST.get("birthday"):
        birthdayform = BirthdayForm(request.POST, instance=request.user)
        if birthdayform.is_valid():
            birthdayform.save()
            return redirect('settings')
    
    if request.POST.get("notifications"):
        request.user.notifications = request.POST.get("notifications") == 'on'
        request.user.save()
        return HttpResponse('')
    
    if request.GET.get("darkmode"):
        request.user.darkmode = request.GET.get("darkmode") == 'true'
        request.user.save()
        return HttpResponse('')
    
    if request.htmx:
        return render(request, "a_users/partials/_settings.html", {'form': form})
    return render(request, "a_users/settings.html", {'form': form})


@login_required
def delete_account(request):
    user = request.user
    if request.method == "POST":
        logout(request)
        user.delete()
        return redirect('index')
    
    return render(request, 'a_users/profile_delete.html')

# ============================================================================
# DProject Users Views
# ============================================================================

def _extract_pol_values(plan_a):
    """
    Return a list of float POL values from any plan_a shape observed in the DB:
      - dict                      → single purchase (new pattern)
      - list[dict]                → multiple purchases (legacy pattern)
      - str (JSON stored as text) → parsed, then handled as above
      - None / '' / {} / []       → []
      - malformed JSON            → []
    Non-numeric POL values are coerced to 0.0 rather than raising.
    """
    import json

    # Unwrap JSON-as-string (TEXT-typed rows, empty strings)
    if isinstance(plan_a, str):
        try:
            plan_a = json.loads(plan_a)
        except (json.JSONDecodeError, TypeError):
            return []

    if not plan_a:
        return []

    # Normalize to a list of records
    if isinstance(plan_a, dict):
        records = [plan_a]
    elif isinstance(plan_a, list):
        records = plan_a
    else:
        return []

    values = []
    for rec in records:
        if not isinstance(rec, dict):
            continue
        raw = (
            rec.get("POL")
            or rec.get("pol")
            or rec.get("Pol")
            or rec.get("pol_value")
            or 0
        )
        try:
            values.append(float(raw or 0))
        except (TypeError, ValueError):
            values.append(0.0)
    return values

def _secondary_alias() -> str:
    """Return the DB alias that holds the members table."""
    return "secondary" if "secondary" in settings.DATABASES else "default"

def _user_not_found(request, username):
    """
    Friendly 'user not found' response.

    - HTMX requests  : return 200 + partial (so #main-content swaps inline)
    - Full page load : return 404 + full template (correct status for SEO)
    """
    context = {"requested_username": username}
    if getattr(request, "htmx", False):
        return render(request, "a_users/partials/_user_not_found.html", context)
    response = render(request, "a_users/user_not_found.html", context)
    response.status_code = 404
    return response

def _empty_bonuses():
    return {
        "pr":  {"rows": [], "count": 0, "total_pol": 0, "gross": 0, "saved": 0, "net": 0},
        "cr":  {"rows": [], "totals": {"count": 0, "gross": 0, "saved": 0, "net": 0}},
        "rt":  {"rows": [], "totals": {"count": 0, "gross": 0, "saved": 0, "net": 0}},
        "grand": {"gross": 0, "saved": 0, "net": 0},
    }
    
    
def _resolve_secondary_user_id(request):
    """
    Return the secondary DB user_id for the currently logged-in Django user,
    or None if it can't be resolved.

    Matches by:
      - Django username == secondary user_id (the common case — wallet as username)
      - Django email == secondary email (fallback for email-based logins)

    No wallet_address lookup (that column was dropped).
    """
    if not request.user.is_authenticated:
        return None

    candidate = getattr(request.user, "username", "") or ""
    email = getattr(request.user, "email", "") or ""

    try:
        alias = _secondary_alias()
        with connections[alias].cursor() as cur:
            cur.execute(
                """
                SELECT user_id FROM users
                WHERE LOWER(user_id) = LOWER(%s)
                   OR (LOWER(email) = LOWER(%s) AND %s <> '')
                LIMIT 1
                """,
                [candidate, email, email],
            )
            row = cur.fetchone()
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning("resolve secondary user_id error: %s", e)
        return None

    return row[0] if row and row[0] else None


def _is_owner(request, member):
    """True if the logged-in user owns this member record."""
    if not request.user.is_authenticated:
        return False
    sec_id = _resolve_secondary_user_id(request)
    if not sec_id:
        return False
    mid = (member.get("user_id") or "").lower()
    return sec_id.lower() == mid

    
def _detect_media_type(upload):
    """Return 'video' if the upload is a video, otherwise 'image'."""
    ctype = getattr(upload, "content_type", "") or ""
    name = (getattr(upload, "name", "") or "").lower()
    if ctype.startswith("video/") or name.endswith((".mp4", ".webm", ".mov", ".m4v")):
        return "video"
    return "image"


def _save_member_media(upload, user_id):
    """Persist an uploaded avatar file and return its public URL."""
    ext = os.path.splitext(upload.name)[1].lower() or ".bin"
    safe_uid = (user_id or "unknown").replace("0x", "")[:16]
    fname = f"avatars/{safe_uid}-{uuid.uuid4().hex}{ext}"
    saved_path = default_storage.save(fname, ContentFile(upload.read()))
    return default_storage.url(saved_path)


@login_required
def user_detail_edit(request, username):
    """
    Edit profile fields for the logged-in member:
      - display name
      - avatar (image or video; URL or file upload)
      - profile_media_type

    Locked fields (never edited here):
      - user_id (the canonical wallet address)
      - email
    """
    alias = _secondary_alias()

    # 1) Load the member
    try:
        with connections[alias].cursor() as cur:
            cur.execute(
                """
                SELECT user_id, referrer_id, email, name, token_id,
                       plan_a, created_at, profile_picture,
                       profile_media_type
                FROM users
                WHERE LOWER(user_id) = LOWER(%s)
                LIMIT 1
                """,
                [username],
            )
            cols = [c[0] for c in cur.description]
            row = cur.fetchone()
    except (OperationalError, ProgrammingError) as e:
        import logging
        logging.getLogger(__name__).warning("user_detail_edit DB error: %s", e)
        raise Http404("ไม่พบผู้ใช้รายนี้ในระบบสมาชิก")

    if not row:
        raise Http404("ไม่พบผู้ใช้รายนี้ในระบบสมาชิก")

    member = dict(zip(cols, row))

    # 2) Only the owner can edit
    if not _is_owner(request, member):
        raise PermissionDenied("คุณไม่สามารถแก้ไขโพรไฟล์ของผู้อื่นได้")

    # 3) Handle POST
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        media_type = (request.POST.get("profile_media_type") or "image").strip()
        if media_type not in ("image", "video"):
            media_type = "image"

        new_media_url = (request.POST.get("profile_picture") or "").strip()
        upload = request.FILES.get("profile_picture_file")
        if upload:
            new_media_url = _save_member_media(upload, member["user_id"])
            media_type = _detect_media_type(upload)

        final_media_url = new_media_url or member.get("profile_picture")

        try:
            with connections[alias].cursor() as cur:
                cur.execute(
                    """
                    UPDATE users
                       SET name = %s,
                           profile_picture = %s,
                           profile_media_type = %s,
                           updated_at = NOW()
                     WHERE LOWER(user_id) = LOWER(%s)
                    """,
                    [name, final_media_url, media_type, member["user_id"]],
                )
        except (OperationalError, ProgrammingError) as e:
            import logging
            logging.getLogger(__name__).warning("user_detail_edit UPDATE error: %s", e)
            raise Http404("ไม่สามารถบันทึกข้อมูลได้")

        messages.success(request, "✅ บันทึกโพรไฟล์เรียบร้อยแล้ว")

        # Re-render the detail page fresh (HTMX friendly)
        # 303 so POST -> GET redirect; browsers/HTMX follow it
        return redirect("a_users:user_detail", username=member["user_id"])

    # 4) GET — render the form (partial for HTMX modal, full page otherwise)
    context = {"member": member}
    if getattr(request, "htmx", False):
        return render(request, "a_users/partials/_user_detail_edit.html", context)
    return render(request, "a_users/user_detail_edit.html", context)


@login_required
def user_detail_view(request, username):
    try:
        alias = _secondary_alias()
    except RuntimeError as e:
        import logging
        logging.getLogger(__name__).error("secondary DB misconfigured: %s", e)
        raise Http404("ระบบสมาชิกยังไม่ได้ตั้งค่า (SECONDARY_DATABASE_URL)")

    # ── Fetch the member from secondary DB ──
    try:
        with connections[alias].cursor() as cur:
            cur.execute(
                """
                SELECT user_id, referrer_id, email, name, token_id,
                       plan_a, created_at, profile_picture,
                       profile_media_type
                FROM users
                WHERE LOWER(user_id) = LOWER(%s)
                LIMIT 1
                """,
                [username],
            )
            cols = [c[0] for c in cur.description]
            row = cur.fetchone()
    except (OperationalError, ProgrammingError) as e:
        import logging
        logging.getLogger(__name__).warning("user_detail DB error: %s", e)
        return _user_not_found(request, username)

    if not row:
        return _user_not_found(request, username)

    member = dict(zip(cols, row))

    # ── Member's own plan_a (JSONB → dict) ──
    plan_a = member.get("plan_a") or {}
    if isinstance(plan_a, str):
        import json
        try:
            plan_a = json.loads(plan_a)
        except json.JSONDecodeError:
            plan_a = {}
    if isinstance(plan_a, list):
        plan_a = plan_a[-1] if plan_a and isinstance(plan_a[-1], dict) else {}

    # ── One cursor, one connection: direct PR list + PR/CR/RT bonuses ──
    direct_referrals = []
    bonus_error = None
    try:
        from a_users.services.bonuses import all_bonuses
    except Exception as e:
        import logging, traceback
        logging.getLogger(__name__).error(
            "import bonuses failed: %s\n%s", e, traceback.format_exc()
        )
        all_bonuses = None
        bonus_error = f"import: {e}"

    try:
        with connections[alias].cursor() as cur:
            # Direct PR list (for the existing Direct PR table)
            cur.execute(
                """
                SELECT user_id, name, email, created_at, plan_a
                FROM users
                WHERE LOWER(referrer_id) = LOWER(%s)
                ORDER BY created_at DESC
                """,
                [member.get("user_id")],
            )
            ref_cols = [c[0] for c in cur.description]
            for r in cur.fetchall():
                row_dict = dict(zip(ref_cols, r))
                pol_values = _extract_pol_values(row_dict.get("plan_a"))
                row_dict["pol_values"] = pol_values
                row_dict["pol"] = sum(pol_values)
                row_dict["purchase_count"] = len(pol_values)
                direct_referrals.append(row_dict)

            # Bonuses on the SAME cursor / SAME secondary connection
            if all_bonuses is not None:
                try:
                    bonuses = all_bonuses(cur, member.get("user_id") or "")
                except Exception as e:
                    import logging, traceback
                    logging.getLogger(__name__).error(
                        "bonus service error: %s\n%s", e, traceback.format_exc()
                    )
                    bonus_error = str(e)
                    bonuses = _empty_bonuses()
            else:
                bonuses = _empty_bonuses()
    except (OperationalError, ProgrammingError) as e:
        import logging
        logging.getLogger(__name__).warning("user_detail DB error: %s", e)
        bonuses = _empty_bonuses()

    # ── Django User for avatar ──
    profile_user = (
        User.objects.filter(username__iexact=username).first()
        or User.objects.filter(username__iexact=member.get("user_id") or "").first()
    )

    context = {
        "member": member,
        "plan_a": plan_a,
        "profile_user": profile_user,
        "direct_referrals": direct_referrals,
        "direct_referrals_count": len(direct_referrals),
        "total_pol": float(bonuses["pr"].get("total_pol", 0)),
        "total_pr_bonus": float(bonuses["pr"]["gross"]),
        "pr_bonus": bonuses["pr"],
        "caring_bonus": bonuses["cr"],
        "return_bonus": bonuses["rt"],
        "grand_bonus": bonuses["grand"],
        "bonus_error": bonus_error,
        "is_owner": _is_owner(request, member),
    }

    template = (
        "a_users/partials/_user_detail_content.html"
        if request.htmx
        else "a_users/user_detail.html"
    )
    return render(request, template, context)