"""Deterministic multilingual plain-text and sanitized HTML email templates."""

import html
from dataclasses import dataclass

from app.services.whatsapp_notifications import format_notification


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    text_body: str
    html_body: str


_SUBJECTS = {
    "registration_ack": {
        "en": "JanSetu: Grievance Registered",
        "hi": "जनसेतु: शिकायत दर्ज हो गई",
        "mr": "जनसेतु: तक्रार नोंदवली गेली",
    },
    "clarification_request": {
        "en": "JanSetu: Clarification Needed for Your Draft",
        "hi": "जनसेतु: आपके मसौदे के लिए स्पष्टीकरण आवश्यक",
        "mr": "जनसेतु: तुमच्या मसुद्यासाठी स्पष्टीकरण आवश्यक",
    },
    "confirmation_request": {
        "en": "JanSetu: Confirm Your Grievance Draft",
        "hi": "जनसेतु: अपने शिकायत मसौदे की पुष्टि करें",
        "mr": "जनसेतु: तुमच्या तक्रार मसुद्याची पुष्टी करा",
    },
    "department_assigned": {
        "en": "JanSetu: Department Assigned",
        "hi": "जनसेतु: विभाग आवंटित",
        "mr": "जनसेतु: विभाग नेमला",
    },
    "progress_update": {
        "en": "JanSetu: Grievance Progress Update",
        "hi": "जनसेतु: शिकायत प्रगति अपडेट",
        "mr": "जनसेतु: तक्रार प्रगती अद्यतन",
    },
    "sla_reminder": {
        "en": "JanSetu: SLA Deadline Reminder",
        "hi": "जनसेतु: SLA समय सीमा अनुस्मारक",
        "mr": "जनसेतु: SLA मुदत स्मरणपत्र",
    },
    "escalation_update": {
        "en": "JanSetu: Escalation Status Update",
        "hi": "जनसेतु: एस्केलेशन स्थिति अपडेट",
        "mr": "जनसेतु: एस्केलेशन स्थिती अद्यतन",
    },
    "resolution": {
        "en": "JanSetu: Grievance Resolution Summary",
        "hi": "जनसेतु: शिकायत समाधान सारांश",
        "mr": "जनसेतु: तक्रार निराकरण सारांश",
    },
    "dispute_ack": {
        "en": "JanSetu: Resolution Dispute Acknowledged",
        "hi": "जनसेतु: समाधान आपत्ति दर्ज",
        "mr": "जनसेतु: निराकरण हरकत नोंदवली",
    },
    "reopened": {
        "en": "JanSetu: Grievance Reopened",
        "hi": "जनसेतु: शिकायत पुनः खोली गई",
        "mr": "जनसेतु: तक्रार पुन्हा उघडली",
    },
    "closed": {
        "en": "JanSetu: Grievance Closed",
        "hi": "जनसेतु: शिकायत बंद",
        "mr": "जनसेतु: तक्रार बंद",
    },
}


def _safe_header(value: str) -> str:
    return " ".join(value.replace("\r", " ").replace("\n", " ").split())[:240]


def render_email_template(
    notification_type: str,
    language: str,
    *,
    reference: str | None = None,
    detail: str | None = None,
    portal_url: str = "",
    sensitive: bool = False,
) -> RenderedEmail:
    lang = language if language in ("en", "hi", "mr") else "en"
    base_subj = _SUBJECTS.get(notification_type, _SUBJECTS["progress_update"])[lang]
    subject = _safe_header(f"{base_subj} ({reference})" if reference and not sensitive else base_subj)

    text_body = format_notification(
        notification_type,
        lang,
        reference=reference,
        detail=detail,
        portal_url=portal_url,
        sensitive=sensitive,
    )
    escaped_subj = html.escape(subject)
    escaped_body = html.escape(text_body).replace("\n", "<br>")
    escaped_portal = html.escape(f"{portal_url}/track" if portal_url else "")
    link_html = (
        f'<p><a href="{escaped_portal}">Open JanSetu Portal</a></p>' if escaped_portal else ""
    )
    html_body = (
        "<!doctype html><html><body>"
        f"<h3>{escaped_subj}</h3>"
        f"<p>{escaped_body}</p>"
        f"{link_html}"
        "</body></html>"
    )
    return RenderedEmail(subject=subject, text_body=text_body, html_body=html_body)
