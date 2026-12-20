# Deploying LearnPulse

Neon (Postgres) + Cloud Run (backend) + Vercel (frontend). Run these in your own
terminal. Never paste keys into a chat, a commit or a screenshot.

## 1. Database

Create a free project at neon.tech and copy its connection string. Change the
start from `postgresql://` to `postgresql+asyncpg://` and leave the rest alone.

```bash
cd backend
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
read -rs DATABASE_URL && export DATABASE_URL    # paste it, press Enter
alembic upgrade head
```

## 2. Check quality before shipping

Get a key at console.groq.com/keys, and set a spending limit there.

```bash
read -rs GROQ_API_KEY && export GROQ_API_KEY
EVAL_JUDGE_MODEL=openai/gpt-oss-20b python -m evals.run --repeat 3
```

## 3. Backend

```bash
gcloud config set project YOUR_PROJECT_ID
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com secretmanager.googleapis.com texttospeech.googleapis.com

printf '%s' "$DATABASE_URL" | gcloud secrets create DATABASE_URL --data-file=-
printf '%s' "$GROQ_API_KEY" | gcloud secrets create GROQ_API_KEY --data-file=-
openssl rand -hex 32 | tr -d '\n' | gcloud secrets create JWT_SECRET_KEY --data-file=-

PROJECT_NUMBER=$(gcloud projects describe YOUR_PROJECT_ID --format='value(projectNumber)')
for s in DATABASE_URL GROQ_API_KEY JWT_SECRET_KEY; do
  gcloud secrets add-iam-policy-binding $s --role=roles/secretmanager.secretAccessor \
    --member="serviceAccount:$PROJECT_NUMBER-compute@developer.gserviceaccount.com"
done

gcloud run deploy learnpulse-backend --source . --region us-central1 \
  --allow-unauthenticated --max-instances 2 \
  --set-secrets DATABASE_URL=DATABASE_URL:latest,GROQ_API_KEY=GROQ_API_KEY:latest,JWT_SECRET_KEY=JWT_SECRET_KEY:latest \
  --set-env-vars 'GOOGLE_CLIENT_ID=YOUR_CLIENT_ID,CORS_ORIGINS=["https://YOUR_APP.vercel.app"]'
```

Open `<service URL>/health`. It should say `{"status":"ok"}`.

## 4. Google sign-in

Google Cloud Console > APIs & Services > Credentials > OAuth client (web):

- Origin: `https://YOUR_APP.vercel.app`
- Redirect: `https://YOUR_APP.vercel.app/api/auth/callback/google`

On the OAuth consent screen, publish the app, or only test users can sign in.

## 5. Frontend

Import the repo in Vercel, set the root directory to `frontend`, and add
`NEXT_PUBLIC_API_URL` (the service URL), `GOOGLE_CLIENT_ID`,
`GOOGLE_CLIENT_SECRET`, `NEXTAUTH_SECRET` (`openssl rand -base64 32`) and
`NEXTAUTH_URL` (the Vercel URL).

## 6. Try it as a stranger

Sign in with a different Google account, upload a PDF, take a quiz. Then
redeploy the backend and check the learning path is still there.
