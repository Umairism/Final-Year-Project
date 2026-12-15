# Gemini Production Operational Runbook & Release Guide

This document defines operational, diagnostic, and deployment procedures for the Google Gemini clinical explanation and patient assistant pipeline in HealSense production.

---

## 1. Controlled Production Release Model

To maintain release integrity and prevent drift on the Oracle production VM:

1. **New Release Checkout**: Always create a clean release directory for each release tag or commit under `/home/opc/healsense-releases/<release>/`. Never run `git pull` inside an existing release directory or detached HEAD worktree.
2. **Preserve Environment Secrets**: Copy the existing production `.env` from `/home/opc/healsense-releases/v1.18-7aa676c/deploy/.env` into `/home/opc/healsense-releases/<release>/deploy/.env` and lock permissions (`chmod 600 deploy/.env`). Never copy credentials from Git, and never print secret values into terminal logs or chat.
3. **Rollback Image Tagging**: Before building, explicitly tag the live container image for immediate rollback:
   ```bash
   OLD_IMAGE_ID=$(sudo docker inspect -f '{{.Image}}' final-year-project-api-1)
   sudo docker tag "$OLD_IMAGE_ID" healsense-api:rollback-pre-<release>
   ```
4. **Database Backup**: Snapshots are saved under `/home/opc/healsense-backups` (directory permission mode 700), never inside the release checkout. Do not hard-code DB user or database name; query the container environment:
   ```bash
   mkdir -p /home/opc/healsense-backups && chmod 700 /home/opc/healsense-backups
   sudo docker compose --env-file deploy/.env --project-name final-year-project -f compose.yaml exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > "/home/opc/healsense-backups/healsense-pre-<release>-$(date +%Y%m%d_%H%M%S).sql"
   ```
   Verify the snapshot is non-empty and begins as a valid PostgreSQL dump:
   ```bash
   BACKUP_FILE=$(ls -t /home/opc/healsense-backups/healsense-pre-<release>-*.sql | head -n 1)
   test -s "$BACKUP_FILE" && head -n 5 "$BACKUP_FILE" | grep -q "PostgreSQL database dump" && echo "BACKUP_VALID"
   ```
5. **Build Candidate Image**: Build the updated API container:
   ```bash
   sudo docker compose --env-file deploy/.env --project-name final-year-project -f compose.yaml build api
   ```
6. **Candidate Smoke-Test**: Before recreating the live service, run a one-off smoke test using `run --rm --no-deps api` to verify Passlib/bcrypt password hashing and verification inside the newly built image:
   ```bash
   sudo docker compose --env-file deploy/.env --project-name final-year-project -f compose.yaml run --rm --no-deps api python -c "from passlib.context import CryptContext; pwd_context = CryptContext(schemes=['bcrypt']); h = pwd_context.hash('candidate_smoke'); assert pwd_context.verify('candidate_smoke', h); print('SMOKE_BCRYPT_OK')"
   ```
7. **Recreate API Service Only**: Recreate only the `api` service to preserve database uptime:
   ```bash
   sudo docker compose --env-file deploy/.env --project-name final-year-project -f compose.yaml up -d --force-recreate api
   ```
8. **Command Formatting Rule**: Every Docker Compose command on the VM must explicitly specify `--env-file deploy/.env --project-name final-year-project -f compose.yaml`.
   > [!CAUTION]
   > Never run or pipe `docker compose config` into logs or chat, as it renders resolved environment variable secrets in plain text.

---

## 2. Production Diagnostic Evidence & Root Cause

During initial production validation of `gemini-3.1-flash-lite`, the UI returned `502 Bad Gateway` on `POST /api/v1/ai/patient-assistant`. Container inspection revealed the actual repeated production log:
```text
WARNING:api.services.gemini_service:status_code=503 upstream_status=service_unavailable reason=None
```

### Differential Probe Matrix (Zero Patient Data, Same Key)

A live differential probe executed directly on the Oracle VM isolated the behavior across transports:

| Probe Type | Model | Transport Endpoint | Result | Diagnostic Finding |
| :--- | :--- | :--- | :--- | :--- |
| `interactions-current-config` | `gemini-3.1-flash-lite` | `v1beta/interactions` | **HTTP 503** | Upstream 503 `service_unavailable` on Interactions endpoint |
| `interactions-minimal` | `gemini-2.5-flash` | `v1beta/interactions` | **HTTP 404** | Model not found on Interactions endpoint |
| `interactions-minimal` | `gemini-2.5-flash-lite` | `v1beta/interactions` | **HTTP 404** | Model not found on Interactions endpoint |
| `generateContent-minimal` | `gemini-3.1-flash-lite` | `v1beta/models/...:generateContent` | **HTTP 200** | **SUCCESS** (text generated cleanly with identical key) |
| `generateContent-minimal` | `gemini-2.5-flash` | `v1beta/models/...:generateContent` | **HTTP 404** | Model not found |
| `generateContent-minimal` | `gemini-2.5-flash-lite` | `v1beta/models/...:generateContent` | **HTTP 404** | Model not found |

**Proven Differential**: The Interactions transport returned HTTP 503 for the deployed key, model, and configuration, while `generateContent` returned HTTP 200 for the exact same key and model in the VM probe.

---

## 3. generateContent Transport Architecture

1. **Endpoint**: `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent`
   - Model name is URL-quoted in path segment.
   - API key passed **only** via `x-goog-api-key` header (never in query string).
2. **Payload Structure**:
   - `contents`: Standard chat turn format (`{"role": "user", "parts": [{"text": user_prompt}]}`).
   - `systemInstruction`: Omitted when empty or whitespace.
   - `generationConfig`: Honours `maxOutputTokens`, `temperature`, and normalized `thinkingConfig` (`thinkingLevel`: `minimal` | `low` | `medium` | `high`, `includeThoughts`: `false`).
3. **Response Parsing**:
   - Extracts text strictly from `candidates[].content.parts[]` where `thought` is not true.
   - Rejects unpopulated responses with sanitized `NO_USABLE_TEXT` upstream error.
4. **Transient Retry Policy**:
   - Automatically retries transient errors (HTTP 429, 500, 502, 503, 504, timeout, network error) with exponential backoff and jitter.
   - Bounded by `GEMINI_MAX_ATTEMPTS` (default: 3, clamped 1..5) and `GEMINI_RETRY_MAX_DELAY_SECONDS` (default: 4.0s).
   - Terminal failure emits exactly one sanitized warning.

---

## 4. File vs. Container Presence Checks (Zero Secret Leakage)

Verify key presence and configuration on the VM without printing secret characters:

```bash
# 1. Count key occurrences in deploy/.env (expected: 1)
grep -c '^GEMINI_API_KEY=' deploy/.env

# 2. Check key length in deploy/.env without printing characters (expected: 39)
awk -F= '/^GEMINI_API_KEY=/{print "key length:", length($2)}' deploy/.env

# 3. Check container environment variable presence and character count
sudo docker compose --env-file deploy/.env --project-name final-year-project -f compose.yaml exec api printenv GEMINI_API_KEY | wc -c

# 4. Compare hash of deploy/.env key against container key (prints only SAME or DIFFERENT and unsets hash variables)
FILE_HASH=$(awk -F= '/^GEMINI_API_KEY=/{printf "%s", $2}' deploy/.env | tr -d '\r\n' | sha256sum | awk '{print $1}')
CONTAINER_HASH=$(sudo docker compose --env-file deploy/.env --project-name final-year-project -f compose.yaml exec api printenv GEMINI_API_KEY | tr -d '\r\n' | sha256sum | awk '{print $1}')
if [ "$FILE_HASH" = "$CONTAINER_HASH" ]; then
  echo "SAME"
else
  echo "DIFFERENT"
fi
unset FILE_HASH CONTAINER_HASH

# 5. Confirm configured model inside container (expected: gemini-3.1-flash-lite)
sudo docker compose --env-file deploy/.env --project-name final-year-project -f compose.yaml exec api printenv GEMINI_MODEL
```

---

## 5. Verification & Log Grep

1. **Verify Startup Log**:
   ```bash
   sudo docker compose --env-file deploy/.env --project-name final-year-project -f compose.yaml logs --tail 30 api | grep "gemini_configured="
   ```
   Expected:
   `gemini_configured=true, gemini_model=gemini-3.1-flash-lite, gemini_key_source=GEMINI_API_KEY, gemini_transport=generateContent`

2. **Public Health Check**:
   ```bash
   curl -f -s "https://healsenseiot.duckdns.org/health"
   ```

3. **Authenticated Provider & Patient Assistant Verification**:
   - Verify provider configuration:
     ```bash
     curl -s -X GET "https://healsenseiot.duckdns.org/api/v1/ai/providers" \
       -H "Authorization: Bearer <USER_JWT_TOKEN>"
     ```
   - Umair logs into the web application in a browser, confirms the assistant panel indicates operational status, and submits a clinical query to verify end-to-end response generation via `generateContent`.

4. **5-Minute Diagnostic Grep**:
   ```bash
   sudo docker compose --env-file deploy/.env --project-name final-year-project -f compose.yaml logs --since 5m api 2>&1 | grep -iE 'healsense\.gemini|gemini_configured|category=' | tail -20
   ```

---

## 6. Diagnostic Category Taxonomy

| Category | Upstream Condition | HTTP Status | Retryable | User-Facing Frontend Message |
| :--- | :--- | :--- | :--- | :--- |
| **`auth_or_permission`** | Status 401/403, or 400 with `API_KEY_INVALID`, `PERMISSION_DENIED`, etc. | `502 Bad Gateway` | `false` | *AI assistant configuration or authorisation problem. Please contact your administrator.* |
| **`model_not_found`** | Status 404 (model retired or invalid) | `502 Bad Gateway` | `false` | *AI assistant model configuration problem. Please contact your administrator.* |
| **`quota_or_rate_limit`** | Status 429 (quota or rate-limit exhaustion) | `502 Bad Gateway` | `true` | *AI assistant quota exceeded. Please wait a moment and retry.* |
| **`upstream_5xx`** | Status 500, 502, 503, 504 from Google | `502 Bad Gateway` | `true` | *AI assistant is temporarily unavailable. Please retry.* |
| **`timeout`** | Read or connect timeout to Google API | `502 Bad Gateway` | `true` | *AI assistant is temporarily unavailable. Please retry.* |
| **`network_error`** | Network / transport connection failure | `502 Bad Gateway` | `true` | *AI assistant is temporarily unavailable. Please retry.* |
| **`unusable_response`** | `NO_USABLE_TEXT` (empty candidates or blocked) | `502 Bad Gateway` | `false` | *AI assistant returned an unusable response. Please retry.* |
| **`unknown`** | Unmapped bare 400 or unexpected code | `502 Bad Gateway` | `false` | *AI assistant is temporarily unavailable. Please retry.* |
