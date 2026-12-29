# Samadhan AI frontend

The citizen and officer portals share a navy, blue and green design system with locally hosted Geist, Geist Mono and Noto Sans Devanagari. The default is light, and the theme switch persists the user's selection in each portal origin. English, Hindi and Marathi selections also persist.

| Surface | Entry point | Data source |
| --- | --- | --- |
| Public website | `/` on the citizen portal | Municipal illustration, quick links, service categories and reporting channels |
| Citizen workspace | `/citizen/dashboard`, `/citizen/grievances` | Owner-scoped drafts and grievances. The dashboard counts up to the latest 100 records. List filters apply to the visible page. |
| Submission and tracking | `/citizen/chat`, `/citizen/grievances/:id` | Existing draft analyze, clarify, preview and confirm endpoints, followed by owner-scoped status history and available case actions |
| Voice and WhatsApp | `/citizen/voice`, `/citizen/whatsapp` in the lab | Existing voice controls and authenticated WhatsApp sandbox. Supporting files remain accessible through the existing lab file endpoints. |
| Notifications | `/citizen/notifications` | Select a grievance to see its simulated lab notifications and open its tracking timeline |
| Officer workspace | `/officer/dashboard`, `/officer/grievances`, `/officer/reviews` | Authorized department queue and filters. Ctrl+K or Cmd+K opens the navigation and reference search dialog. |
| Officer intelligence | `/officer/sla`, `/officer/incidents`, `/officer/work-orders`, `/officer/knowledge`, `/officer/agents`, `/officer/analytics` | SLA assessments, case-scoped interventions and evidence, local workflow events and actual department aggregates |
| Administration | `/admin`, `/admin/departments`, `/admin/categories`, `/admin/users`, `/admin/audit-logs` on the officer portal | Existing admin directory and audit scopes, checked by FastAPI |

Start the portals against the configured backend using the [local setup](LOCAL_SETUP.md) or the [judging lab instructions](../README.md#run-the-windows-judging-lab). The original routes remain available.

The current API supports turn-based draft intake, case-scoped work orders and historical evidence, per-case notifications and read-only administrative directories. Live WhatsApp, streaming chat, password recovery, global evidence search, notification read receipts and administrative writes require additional API capabilities. Charts display available counts without extrapolating compliance rates or comparison periods.
