from dataclasses import dataclass, field


@dataclass
class AdapterProfile:
    code: str
    name: str
    supports_automated_fill: bool = True
    supports_automated_submit: bool = True
    requires_auth_session: bool = False
    is_handoff_only: bool = False
    apply_button_selectors: list[str] = field(default_factory=lambda: [
        "button[type='submit']",
        "input[type='submit']",
        "button:has-text('Submit Application')",
        "button:has-text('Submit')",
        "button:has-text('Apply Now')",
        "button:has-text('Apply')",
    ])
    next_button_selectors: list[str] = field(default_factory=lambda: [
        "button:has-text('Next')",
        "button:has-text('Continue')",
        "button:has-text('Save & Continue')",
        "button[data-action='next']",
    ])
    confirmation_selectors: list[str] = field(default_factory=lambda: [
        "[data-testid='application-confirmation']",
        ".application-confirmation",
        ".confirmation-message",
        "#application_confirmation",
        "[role='status']",
    ])
    notes: str = ""


ADAPTER_REGISTRY: dict[str, AdapterProfile] = {
    "greenhouse": AdapterProfile(
        code="greenhouse",
        name="Greenhouse ATS Adapter",
        apply_button_selectors=[
            "#submit_app",
            "button[type='submit']",
            "input[type='submit']",
            "button:has-text('Submit Application')",
        ],
        confirmation_selectors=[
            "#application_confirmation",
            "[data-testid='application-confirmation']",
            ".confirmation",
        ],
        notes="Supports standard Greenhouse application forms and resume upload.",
    ),
    "lever": AdapterProfile(
        code="lever",
        name="Lever ATS Adapter",
        apply_button_selectors=[
            "button[data-qa='btn-submit']",
            "button[type='submit']",
            "button:has-text('Submit application')",
        ],
        confirmation_selectors=[
            "[data-qa='msg-submit-success']",
            ".application-confirmation",
        ],
        notes="Supports standard Lever application forms; pauses on hCaptcha.",
    ),
    "ashby": AdapterProfile(
        code="ashby",
        name="Ashby ATS Adapter",
        apply_button_selectors=[
            "button[type='submit']",
            "button:has-text('Submit Application')",
        ],
        notes="Supports Ashby application forms.",
    ),
    "workable": AdapterProfile(
        code="workable",
        name="Workable ATS Adapter",
        apply_button_selectors=[
            "button[data-ui='submit-application']",
            "button[type='submit']",
        ],
        notes="Supports Workable application forms.",
    ),
    "smartrecruiters": AdapterProfile(
        code="smartrecruiters",
        name="SmartRecruiters Adapter",
        supports_automated_submit=False,
        notes="Detects and fills standard SmartRecruiters fields; pauses before final SmartApply submit/account wall.",
    ),
    "generic_playwright": AdapterProfile(
        code="generic_playwright",
        name="Generic Career Form Playwright Adapter",
        notes="Fallback adapter for standard HTML and multi-step company career forms.",
    ),
    # Assisted portal adapters (respect auth/ToS/anti-bot boundaries)
    "linkedin": AdapterProfile(
        code="linkedin",
        name="LinkedIn Assisted Session Adapter",
        supports_automated_submit=False,
        requires_auth_session=True,
        apply_button_selectors=["button:has-text('Easy Apply')", "button:has-text('Next')"],
        notes="Requires user-owned authenticated session; pauses before final submit or on checkpoint.",
    ),
    "naukri": AdapterProfile(
        code="naukri",
        name="Naukri Assisted Handoff Adapter",
        supports_automated_submit=False,
        requires_auth_session=True,
        is_handoff_only=True,
        notes="Requires authenticated Naukri session/OTP; prepares resume & answers for user handoff.",
    ),
    "indeed": AdapterProfile(
        code="indeed",
        name="Indeed Assisted Handoff Adapter",
        supports_automated_submit=False,
        requires_auth_session=True,
        is_handoff_only=True,
        notes="Bot-protected portal; prepares resume & answers or follows direct employer ATS link.",
    ),
    "internshala": AdapterProfile(
        code="internshala",
        name="Internshala Assisted Session Adapter",
        supports_automated_submit=False,
        requires_auth_session=True,
        notes="Requires user login session; prepares screening answers & hands off final review.",
    ),
    "wellfound": AdapterProfile(
        code="wellfound",
        name="Wellfound Assisted Handoff Adapter",
        supports_automated_submit=False,
        requires_auth_session=True,
        is_handoff_only=True,
        notes="Login & bot-protected; provides prepared handoff.",
    ),
    "cutshort": AdapterProfile(
        code="cutshort",
        name="Cutshort Assisted Handoff Adapter",
        supports_automated_fill=False,
        supports_automated_submit=False,
        requires_auth_session=True,
        is_handoff_only=True,
        notes="OTP login gated; prepared handoff with resume & verified answers.",
    ),
    "foundit": AdapterProfile(
        code="foundit",
        name="Foundit Assisted Handoff Adapter",
        supports_automated_fill=False,
        supports_automated_submit=False,
        requires_auth_session=True,
        is_handoff_only=True,
        notes="Login/OTP gated; prepared handoff.",
    ),
    "ycombinator": AdapterProfile(
        code="ycombinator",
        name="Y Combinator (Work at a Startup) Assisted Adapter",
        supports_automated_submit=False,
        requires_auth_session=True,
        notes="Direct company ATS links apply automatically; Work at a Startup applications require user login session.",
    ),
    "instahyre": AdapterProfile(
        code="instahyre",
        name="Instahyre Assisted Handoff Adapter",
        supports_automated_fill=False,
        supports_automated_submit=False,
        requires_auth_session=True,
        is_handoff_only=True,
        notes="Candidate invite account required; prepared resume and verified answers ready for handoff.",
    ),
}


def select_adapter(job) -> AdapterProfile:
    ats = (job.ats_platform or "").lower()
    src = (job.source_code or "").lower()
    url = (job.apply_url or "").lower()

    for key in ["greenhouse", "lever", "ashby", "workable", "smartrecruiters"]:
        if ats == key or key in url:
            return ADAPTER_REGISTRY[key]

    for portal in ["linkedin", "naukri", "indeed", "internshala", "wellfound", "cutshort", "foundit", "ycombinator", "instahyre"]:
        if src == portal or f"{portal}." in url or (portal == "ycombinator" and "workatastartup.com" in url):
            return ADAPTER_REGISTRY[portal]

    if src in {"glassdoor", "timesjobs", "shine", "hirist", "freshersworld", "apna"}:
        return AdapterProfile(
            code=src,
            name=f"{src.title()} Manual Handoff Adapter",
            supports_automated_fill=False,
            supports_automated_submit=False,
            requires_auth_session=True,
            is_handoff_only=True,
            notes=f"{src.title()} does not allow automated unauthenticated submission; prepared handoff generated.",
        )

    return ADAPTER_REGISTRY["generic_playwright"]
