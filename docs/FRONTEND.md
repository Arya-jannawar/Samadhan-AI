# Samadhan AI frontend

The citizen and officer portals share a navy, blue and green design system with locally hosted Geist, Geist Mono and Noto Sans Devanagari. The default is light, and the theme switch persists the user's selection in each portal origin. English, Hindi and Marathi selections also persist.

| Surface | Entry point | Data source |
| --- | --- | --- |
| Public website | `/` on the citizen portal | Interactive multilingual demo, category suggestions, agent workflow, sample officer dashboard and FAQs |
| Citizen workspace | `/citizen/dashboard`, `/citizen/grievances` | Owner-scoped drafts and grievances. The dashboard counts up to the latest 100 records. List filters apply to the visible page. |
| Submission and tracking | `/citizen/chat`, `/citizen/grievances/:id` | Existing draft analyze, clarify, preview and confirm endpoints, followed by owner-scoped status history and available case actions |
| Voice and WhatsApp | `/citizen/voice`, `/citizen/whatsapp` in the lab | Existing voice controls and authenticated WhatsApp sandbox. Supporting files remain accessible through the existing lab file endpoints. |
| Notifications | `/citizen/notifications` | Select a grievance to see its simulated lab notifications and open its tracking timeline |
| Officer workspace | `/officer/dashboard`, `/officer/grievances`, `/officer/reviews` | Authorized department queue and filters. Ctrl+K or Cmd+K opens the navigation and reference search dialog. |
| Officer intelligence | `/officer/sla`, `/officer/incidents`, `/officer/work-orders`, `/officer/knowledge`, `/officer/agents`, `/officer/analytics` | SLA assessments, case-scoped interventions and evidence, local workflow events and actual department aggregates |
| Administration | `/admin`, `/admin/departments`, `/admin/categories`, `/admin/users`, `/admin/audit-logs` on the officer portal | Existing admin directory and audit scopes, checked by FastAPI |

Start the portals against the configured backend using the [local setup](LOCAL_SETUP.md) or the [judging lab instructions](../README.md#run-the-windows-judging-lab). The original routes remain available.

The current API supports turn-based draft intake, case-scoped work orders and historical evidence, per-case notifications and read-only administrative directories. The [optional WhatsApp integration](WHATSAPP.md) adds number linking in citizen settings and text intake. Streaming chat, password recovery, global evidence search, notification read receipts and administrative writes require additional API capabilities. Charts display available counts without extrapolating compliance rates or comparison periods.


## Public landing page

The existing Vite launcher serves the shared landing page at `/`. For the prerendered Next.js App Router entry, use Node 24 and run `npm run build:landing` then `npm run start:landing` from `apps/citizen-portal`. Use `npm run dev:landing` for development. Keep the citizen portal running alongside Next.js. Set `CITIZEN_ORIGIN` at build time to its trusted origin, including its API proxy. The default is `http://127.0.0.1:5173`.

Set `NEXT_PUBLIC_OFFICER_URL` for Next or `VITE_OFFICER_URL` for Vite when the officer portal uses a separate origin. Outside local development the default is `/officer/`. Only set `NEXT_PUBLIC_LAB=true` when the target citizen portal enables `VITE_PHASE10_LAB=true`. All previews and statistics on the public landing page use synthetic data. The voice preview requires no microphone. Category suggestions are display hints and cannot override classification.
