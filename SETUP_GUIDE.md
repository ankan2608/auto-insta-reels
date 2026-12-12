# Step-by-Step \$0 Cloud Setup Guide (PC Off 24/7)

Everything below is **\$0 and requires no credit card**.

---

## Step 1: Get Your Free Gemini API Key (Google AI Studio)

1. Open [Google AI Studio](https://aistudio.google.com/) and sign in with a Google account.
2. Click **Get API key** -> **Create API key**.
3. Copy the key. Keep it on the free tier (no billing account needed) — this becomes your `GEMINI_API_KEY` secret.

---

## Step 2: (Optional) Get a Free Pexels API Key for Stock B-Roll

If skipped, the pipeline automatically renders animated dark-gradient motion backgrounds. To include real HD vertical B-roll:

1. Create a free account at [Pexels API](https://www.pexels.com/api/).
2. Generate an API key — this becomes `PEXELS_API_KEY`.

---

## Step 3: Set Up Free Instagram Auto-Posting (Pick Easiest Method)

Personal Instagram accounts cannot use official auto-posting APIs. Switch your Instagram account to **Creator** or **Business** in the app (**Settings & activity -> Account type and tools**). Then pick **one** of these three free methods:

### Method A (Easiest Direct API — No Business Suite, No Facebook Page)
1. Go to [Meta for Developers](https://developers.facebook.com/) -> open your app (e.g., `iammera`).
2. In the left sidebar, click **Use cases** (or **Add product**) and add **Instagram** (**API setup with Instagram login**).
3. Under **Generate access tokens**, click **Add account** and log in directly with your **Instagram username and password**.
4. Click **Generate token** next to your Instagram account and copy the `IGA...` token -> this is `IG_ACCESS_TOKEN` (you don't even need `IG_USER_ID`, the script resolves it automatically).
5. Verify it locally:
   `.\.venv\Scripts\python.exe -m src.check_instagram "PASTE_YOUR_TOKEN_HERE"`

### Method B (Zero Meta Developer Portal — Make.com Webhook, 1,000 Free Ops/Month)
1. Create a free account on [Make.com](https://www.make.com/) -> **Create a new scenario**.
2. Trigger: **Webhooks -> Custom webhook** -> copy the webhook URL -> save it as GitHub Secret `MAKE_WEBHOOK_URL`.
3. Action: **Instagram for Business -> Create a Reel Post** -> sign in via OAuth popup and map `video_url` + `caption` from the webhook.
4. Turn the scenario **ON**.

### Method C (Meta Business Suite System User — Never-Expiring Token)
1. Link your Instagram account to a Facebook Page, add your Meta App + Page + IG under **Meta Business Settings -> Business assets**, and create an **Admin** System User with a **Never** token (`instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`).
2. Run `.\.venv\Scripts\python.exe -m src.check_instagram "TOKEN"` to print your `IG_USER_ID`.

---

## Step 4: Upload to GitHub & Enable Cloud Automation

1. Create a free GitHub account at [github.com](https://github.com) and create a new repository (e.g., `auto-insta-reels`).
   - **Private repo** includes **2,000 free Linux minutes/month** (~100–120 min/month used for 1 daily Reel).
   - **Public repo** includes **unlimited** free minutes (still keep all tokens in **Secrets**, never in files).
2. Upload all files from this folder into your GitHub repository (via GitHub Desktop, `git push`, or GitHub web **Add file -> Upload files**, making sure `.github/workflows/auto_reel.yml` is included).
3. In your GitHub repository, open **Settings -> Secrets and variables -> Actions -> New repository secret** and add:
   - `GEMINI_API_KEY`
   - `IG_USER_ID`
   - `IG_ACCESS_TOKEN`
   - `PEXELS_API_KEY` *(optional)*
4. Open the **Actions** tab -> select **Auto Instagram Reels** -> click **Run workflow**.
   - Start with `dry_run: true` to download and inspect `reel.mp4` from the workflow **Artifacts** before turning on live posting.
   - Once you're happy with the video, run with `dry_run: false` or let the daily cron schedule post automatically while your PC is off!
