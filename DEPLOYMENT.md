# Deploying LearnPulse

| | Laptop | Live |
|---|---|---|
| Frontend | `npm run dev` | Vercel |
| Backend | `uvicorn` | Cloud Run |
| Database | Local Postgres | Neon |
| Secrets | `backend/.env` | Secret Manager |

Never put keys in this file, in git or in a chat.

## 0. Before you start
- [ ] Phases 0 and 1 in docs/PLAN.md are done
- [ ] `pytest -q` passes, and the eval scores are good enough
- [ ] Groq has a spending limit

## 1. Live database (once)
Create a Neon project and copy its connection string. Change the start to
`postgresql+asyncpg://`. Then, from `backend/`:

```bash
read -rs LIVE_DB          # paste it, press Enter
DATABASE_URL="$LIVE_DB" alembic upgrade head
```

## 2. Secrets and image registry (once)
Secrets (keys, the database address) go in Secret Manager. Plain settings that aren't
secret (the Google client ID, the allowed site) stay as environment variables, so they're
easy to read and change. The text-to-speech key file isn't needed live: Cloud Run's own
service account signs in to Google.

```bash
gcloud config set project learn-pulse-494314
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com secretmanager.googleapis.com texttospeech.googleapis.com

read -rs GROQ             # paste the key, press Enter
printf '%s' "$LIVE_DB" | gcloud secrets create DATABASE_URL --data-file=-
printf '%s' "$GROQ" | gcloud secrets create GROQ_API_KEY --data-file=-
openssl rand -hex 32 | tr -d '\n' | gcloud secrets create JWT_SECRET_KEY --data-file=-

NUM=$(gcloud projects describe learn-pulse-494314 --format='value(projectNumber)')
for s in DATABASE_URL GROQ_API_KEY JWT_SECRET_KEY; do
  gcloud secrets add-iam-policy-binding $s --role=roles/secretmanager.secretAccessor \
    --member="serviceAccount:$NUM-compute@developer.gserviceaccount.com"
done

gcloud artifacts repositories create learnpulse --repository-format=docker \
  --location=us-central1 --description="LearnPulse backend images"
```
If a secret already exists, use `gcloud secrets versions add NAME --data-file=-`.

## 3. Backend (every release)
Run any new migration on Neon first (step 1). Then, from `backend/`, build an image tagged
with the git commit, store it in Artifact Registry, and deploy that exact image:

```bash
IMAGE=us-central1-docker.pkg.dev/learn-pulse-494314/learnpulse/backend:$(git rev-parse --short HEAD)
gcloud builds submit --tag "$IMAGE" .
gcloud run deploy learnpulse-backend --image "$IMAGE" --region us-central1 \
  --allow-unauthenticated --max-instances 2 \
  --set-secrets DATABASE_URL=DATABASE_URL:latest,GROQ_API_KEY=GROQ_API_KEY:latest,JWT_SECRET_KEY=JWT_SECRET_KEY:latest \
  --set-env-vars '^|^GOOGLE_CLIENT_ID=YOUR_CLIENT_ID|CORS_ORIGINS=["https://website-mvp-rouge.vercel.app"]'
```
Open `SERVICE_URL/health`. It should say `{"status":"ok"}`.

Commit before building, so the tag points at code that's in git.

## 4. Google sign-in (once)
In the OAuth client:
- Origin: `https://website-mvp-rouge.vercel.app`
- Redirect: `https://website-mvp-rouge.vercel.app/api/auth/callback/google`

Publish the consent screen, or only test users can sign in.

## 5. Frontend
In Vercel, set the root directory to `frontend` and add `NEXT_PUBLIC_API_URL`
(the service URL), `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `NEXTAUTH_SECRET`
and `NEXTAUTH_URL`. Redeploy after changing any of them.

## 6. Check it as a stranger
- [ ] Sign in with a different Google account, on a phone
- [ ] Upload a PDF, take a quiz, and see progress change
- [ ] Redeploy the backend, and check the data is still there

## If it breaks
```bash
gcloud run services logs read learnpulse-backend --region us-central1 --limit 50
gcloud run revisions list --service learnpulse-backend --region us-central1
gcloud run services update-traffic learnpulse-backend --region us-central1 --to-revisions OLD_REVISION=100
# or redeploy any earlier image by its commit:
gcloud artifacts docker images list us-central1-docker.pkg.dev/learn-pulse-494314/learnpulse/backend
```