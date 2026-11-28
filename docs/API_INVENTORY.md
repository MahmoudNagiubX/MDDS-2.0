# Existing API and route inventory

This inventory describes the Flask routes present in Phase 02. Most workflows
are server-rendered HTML forms; they are not JSON APIs. POST forms require the
Flask-WTF CSRF token unless noted otherwise.

| Method and route | Auth | Purpose and request | Response / verification |
|---|---|---|---|
| `GET /api/health` | No | Process liveness; no input | JSON `{"status":"ok"}`; automated test |
| `GET /api/ready` | No | Checks SQLite and reports cached model/configuration state; performs no model load or provider request | JSON service states; 200 when ready, otherwise 503; automated test |
| `GET /` | No | Welcome page | HTML; route smoke test |
| `GET, POST /register` | No | HTML registration form; POST fields `username`, `email`, `password`, `confirm_password` | Redirect/flash on POST; registration test |
| `GET, POST /login` | No | Login form; POST fields `identifier`, `password` | Redirect/flash; login test |
| `GET /dashboard` | Yes | User dashboard | HTML or redirect to login; access test |
| `GET, POST /heart-disease` | Yes | Heart form fields: `age`, `sex`, `cp`, `trestbps`, `chol`, `fbs`, `restecg`, `thalach`, `exang`, `oldpeak`, `slope`, `ca`, `thal` | HTML result/flash; service and persistence tests |
| `GET, POST /brain-tumor` | Yes | MRI upload as multipart field `mri_image` | HTML result/flash; image validation and privacy tests |
| `GET /brain-image/<filename>` | Session owner | Reads the current session's private uploaded image | Image or 404; ownership test |
| `GET, POST /chatbot` | Yes | HTML chat; POST field `message` and optional `mode` | HTML reply/error; provider behavior is mocked in tests |
| `GET /settings` | Yes | Profile and settings page | HTML or login redirect |
| `POST /settings/change-password` | Yes | `old_password`, `new_password`, `confirm_password` | Redirect/flash |
| `POST /settings/clear-history` | Yes | Clears the signed-in user's prediction history | Redirect/flash |
| `POST /settings/delete-account` | Yes | Deletes the signed-in user's account and owned rows | Redirect/flash; transaction test |
| `GET /reports/heart/<log_id>` | Yes, owner | Generates the user's heart prediction PDF | PDF or redirect; PDF and ownership test |
| `GET /reports/brain/<log_id>` | Yes, owner | Generates the user's brain prediction PDF | PDF or redirect |
| `POST /logout` | Yes | Clears session and its temporary MRI upload | Redirect; authentication test |

`ready` model states are `ready`, `not_loaded`, or `unavailable`. It does not
load large artifacts. `medical_assistant` is `configured` when a Groq key is
present and `unavailable` otherwise; this does not verify provider reachability.

## React integration boundary

No React-specific prediction, profile, history, chat, or report JSON API is
implemented in this phase. Existing page/form routes remain the compatibility
surface. The request and response contracts for future React integration are
provisional and should be agreed in Phase 08 before implementation.
