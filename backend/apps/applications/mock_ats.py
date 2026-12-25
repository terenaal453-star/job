"""
Built-in Mock ATS Application Portal used strictly for automated testing and
local E2E Playwright verification (never submits to real employers).
"""
import uuid
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt

MOCK_SUBMISSIONS: list[dict] = []


def mock_ats_step1(request, slug="demo-swe"):
    html = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Mock ATS - {slug} Application</title></head>
<body style="font-family:system-ui;max-width:640px;margin:2rem auto;padding:1rem;">
  <h1>Apply for {slug}</h1>
  <form id="step1-form" method="post" enctype="multipart/form-data" action="/mock-ats/{slug}/step2/">
    <div class="form-group">
      <label for="full_name">Full Name *</label>
      <input id="full_name" name="full_name" type="text" required />
    </div>
    <div class="form-group">
      <label for="email">Email Address *</label>
      <input id="email" name="email" type="email" required />
    </div>
    <div class="form-group">
      <label for="phone">Phone Number *</label>
      <input id="phone" name="phone" type="tel" required />
    </div>
    <div class="form-group">
      <label for="resume_file">Resume Upload *</label>
      <input id="resume_file" name="resume_file" type="file" required />
    </div>
    <button type="submit" data-action="next">Next</button>
  </form>
</body>
</html>"""
    return HttpResponse(html)


@csrf_exempt
def mock_ats_step2(request, slug="demo-swe"):
    full_name = request.POST.get("full_name", "")
    email = request.POST.get("email", "")
    phone = request.POST.get("phone", "")
    has_file = "resume_file" in request.FILES
    resume_name = request.FILES["resume_file"].name if has_file else ""
    html = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Mock ATS - Step 2 ({slug})</title></head>
<body style="font-family:system-ui;max-width:640px;margin:2rem auto;padding:1rem;">
  <h1>Additional Questions — {slug}</h1>
  <form id="step2-form" method="post" action="/mock-ats/{slug}/submit/">
    <input type="hidden" name="full_name" value="{full_name}" />
    <input type="hidden" name="email" value="{email}" />
    <input type="hidden" name="phone" value="{phone}" />
    <input type="hidden" name="resume_name" value="{resume_name}" />
    <div class="form-group">
      <label for="expected_salary">What is your expected salary? *</label>
      <input id="expected_salary" name="expected_salary" type="text" required />
    </div>
    <div class="form-group">
      <label for="work_mode_pref">Preferred work mode *</label>
      <select id="work_mode_pref" name="work_mode_pref" required>
        <option value="">-- Select --</option>
        <option value="Hybrid">Hybrid</option>
        <option value="Remote">Remote</option>
        <option value="Onsite">Onsite</option>
      </select>
    </div>
    <fieldset class="form-group">
      <legend>Willing to relocate? *</legend>
      <label for="reloc_yes"><input id="reloc_yes" type="radio" name="relocate" value="Yes" required /> Yes</label>
      <label for="reloc_no"><input id="reloc_no" type="radio" name="relocate" value="No" /> No</label>
    </fieldset>
    <div class="form-group">
      <label for="confirm_accuracy"><input id="confirm_accuracy" name="confirm_accuracy" type="checkbox" value="Yes" required /> I confirm all information provided is accurate *</label>
    </div>
    <button type="submit" id="submit_app">Submit Application</button>
  </form>
</body>
</html>"""
    return HttpResponse(html)


@csrf_exempt
def mock_ats_submit(request, slug="demo-swe"):
    required = ["full_name", "email", "expected_salary", "work_mode_pref", "relocate"]
    missing = [f for f in required if not (request.POST.get(f) or "").strip()]
    if missing:
        return HttpResponse(
            f"<div class='error-message'>This field is required: {', '.join(missing)}</div>",
            status=400,
        )
    ref_id = f"JP-{uuid.uuid4().hex[:8].upper()}"
    MOCK_SUBMISSIONS.append({
        "slug": slug,
        "ref_id": ref_id,
        "full_name": request.POST.get("full_name"),
        "email": request.POST.get("email"),
        "expected_salary": request.POST.get("expected_salary"),
        "work_mode_pref": request.POST.get("work_mode_pref"),
        "relocate": request.POST.get("relocate"),
        "resume_name": request.POST.get("resume_name"),
    })
    html = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Application Submitted</title></head>
<body style="font-family:system-ui;max-width:640px;margin:2rem auto;padding:1rem;">
  <div id="application_confirmation" data-testid="application-confirmation">
    <h1>Thank you for applying to {slug}!</h1>
    <p>Your application has been submitted successfully.</p>
    <p>Confirmation ID: <strong>{ref_id}</strong></p>
  </div>
</body>
</html>"""
    return HttpResponse(html)


def mock_ats_captcha(request, slug="captcha-test"):
    html = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Protected Application</title></head>
<body>
  <h1>Please complete verification</h1>
  <div class="g-recaptcha" data-sitekey="mock-sitekey" data-captcha="true">
    I am not a robot - Verify you are human
  </div>
  <form><input name="email" type="email" /><button type="submit">Apply</button></form>
</body>
</html>"""
    return HttpResponse(html)


def mock_ats_uncertain(request, slug="uncertain-test"):
    html = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Form</title></head>
<body>
  <form method="post" action="/mock-ats/uncertain-done/">
    <label for="full_name">Full Name *</label>
    <input id="full_name" name="full_name" type="text" required />
    <button type="submit">Submit Application</button>
  </form>
</body>
</html>"""
    return HttpResponse(html)


@csrf_exempt
def mock_ats_uncertain_done(request):
    return HttpResponse("<html><body><div>Processed request.</div></body></html>")
