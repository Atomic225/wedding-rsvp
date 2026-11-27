# Wedding RSVP & Guest Logistics (100% Free — Streamlit + GitHub)

A 100% free, mobile-friendly Wedding RSVP & Guest Logistics app that starts completely blank so you enter your own wedding details, events, hotel/home stay locations, and guest list. All edits and guest RSVPs save directly to `data/wedding_data.json` in your GitHub repository.

## 5-Minute Free Deployment (Streamlit Community Cloud + GitHub)

1. **Create a GitHub Repo:** Upload all files from this folder (`app.py`, `requirements.txt`, `.streamlit/config.toml`, `data/wedding_data.json`) to a new **private or public** GitHub repository (e.g. `your-username/wedding-rsvp`).
2. **Create a GitHub Personal Access Token:**
   - Go to **GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens**.
   - Grant **Contents: Read and write** permission for your `wedding-rsvp` repo and copy the token.
3. **Deploy Free on Streamlit Community Cloud:**
   - Go to `https://share.streamlit.io`, click **New app**, select your `wedding-rsvp` repo, and set Main file path to `app.py`.
4. **Add Secrets (in Streamlit App Settings → Secrets):**
   ```toml
   GITHUB_TOKEN = "github_pat_your_token_here"
   GITHUB_REPO = "your-username/wedding-rsvp"
   GITHUB_BRANCH = "main"
   ADMIN_PIN = "1234"
   ```
5. **Configure Your Wedding:**
   - Open your live URL (`https://your-app.streamlit.app`), unlock **Host Admin**, set your wedding title, dates, hotel/home locations, events, and paste your live Streamlit URL under **Your Hosted Streamlit URL** so every `{invite_link}` points to your live site (`https://your-app.streamlit.app/?guest=<phone>`).
