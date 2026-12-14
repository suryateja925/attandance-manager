# Frontend deployment guide

This frontend is ready to be hosted on Vercel or Netlify.

## 1) Deploy the frontend

### Vercel
- Import the project from this repo.
- Set the project root to the `frontend` folder.
- Use the default build command:
  - `npm install`
  - `npm run build`
- Set the output directory to:
  - `dist`

### Netlify
- Import the project.
- Set the project root to the `frontend` folder.
- Build command:
  - `npm run build`
- Publish directory:
  - `dist`

## 2) Configure the API URL

The UI reads the API URL from the environment variable `VITE_API_BASE_URL`.

Create a production environment variable in Vercel or Netlify:

```bash
VITE_API_BASE_URL=https://your-backend-domain.com/api
```

If you leave it unset, the app falls back to `/api` and expects the backend to be on the same origin.

## 3) Deploy the backend separately

Because this project includes a FastAPI backend, it cannot be hosted as a pure static site on Vercel or Netlify without a serverless wrapper.

Recommended options:
- Render
- Railway
- Fly.io
- Azure App Service
- any VPS that can run `uvicorn app.main:app --host 0.0.0.0 --port 8000`

Then set `VITE_API_BASE_URL` to that backend URL.
