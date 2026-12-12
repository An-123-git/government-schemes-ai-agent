# Government Schemes AI Agent

Created by Anish CodeLab

A Streamlit web app that finds the Indian central government schemes a person is entitled to, explains why, lists the documents to carry and tells them where to apply. It remembers every user by name, so their profile and past conversations are still there after they close the app.

## Features
- **Sign in with name + 4-digit PIN.** Profile and full chat history are saved in a local SQLite database and come back on the next visit ("Welcome back, Sita!").
- **Chat Assistant** in English, Hindi or Hinglish.
  - With an `ANTHROPIC_API_KEY`: natural conversation powered by Claude, which calls the eligibility engine as a tool (it never invents eligibility).
  - Without a key: a guided assistant that understands simple answers (`haan`, `nahi`, `8,000`, `1.2 lakh`, `kisan`) and asks the next most useful question.
- **Dashboard**: eligible / likely counts, profile completeness, top recommendations, schemes by category, questions that unlock more schemes, downloadable checklist.
- **My Profile**: edit every answer in one form.
- **Scheme Explorer**: search and filter 61 central schemes across 12 categories.
- **History**: every past conversation by date, transcript download, clear chat, delete account.

## Project structure
```
app.py              Streamlit UI (all pages)
agent.py            Chat agent (Claude mode + guided mode)
schemes.py          Scheme catalogue + eligibility engine
memory.py           SQLite memory (users, profiles, messages)
images/logo_round.png  Round logo shown at the top-left
images/icon.ico        App icon for the Windows desktop app
desktop_app.py         Windows app: opens the website in its own window
setup_wizard.py        Windows installer wizard (GovSchemesAI-Setup.exe)
win_install.py         Shortcuts, Installed-apps entry, uninstall
build_app.ps1          Builds dist\GovSchemesAI-Setup.exe
android/               Android app (opens your deployed website)
.github/workflows/     Builds the Android and iPhone apps on GitHub
.streamlit/         Theme config and secrets template
requirements.txt
```

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```
Optional AI chat: copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and add your key.

## Windows app (Setup.exe)
Build the installer:
```powershell
powershell -ExecutionPolicy Bypass -File build_app.ps1
```
This makes `dist\GovSchemesAI-Setup.exe`. Run it to install the app: it adds Desktop and Start menu
icons and appears in **Settings › Apps › Installed apps**, where it can be uninstalled.
The app saves every user's profile and chats in `%LOCALAPPDATA%\GovSchemesAI`, so memory is kept
after the app is closed (and after uninstalling).

## Phone app (Android)
**Install on your phone:** open the latest Release on GitHub, tap
**Govt Schemes AI – Phone App (Android)**, then tap **Install** (allow "Install unknown apps" if asked).

### Build it yourself
The Android app opens your deployed Streamlit website full screen, so deploy the website first.
1. Push this folder to GitHub (the workflow is in `.github/workflows/android-apk.yml`).
2. On GitHub open **Actions › Build Android app › Run workflow**, paste your website address
   (e.g. `https://your-app.streamlit.app`) and run it.
3. When it finishes (about 5 minutes), open the run and download **Govt-Schemes-AI-Phone-App-Android**.
4. Unzip it, copy the phone app file to your phone and open it (allow "Install unknown apps").

If the phone app is built without your address, the app asks for it on first launch and remembers it.
To change it later, turn off internet, open the app and tap **Change website address**.

## Phone app (iPhone)
**Govt Schemes AI – Phone App (iPhone)** on the Release page opens the same website full screen, using the
iPhone's own listening and voices for the voice assistant. The `ios/` folder holds the Swift app;
`.github/workflows/ios-app.yml` builds it on GitHub's Macs (free for public repositories).

Apple installs apps normally only from the App Store (that needs a paid Apple developer account). Free options:
- **Sideloadly** (sideloadly.io) on a PC or Mac: drag the iPhone app file in, sign in with your free Apple ID,
  press Start, then on the iPhone trust it under **Settings › General › VPN & Device Management** (and turn on
  **Developer Mode** on iOS 16+). With a free Apple ID it must be refreshed every 7 days.
- No install at all: open the website in Safari and tap **Share › Add to Home Screen**.

## Deploy with Git (Streamlit Community Cloud)
1. Create a new GitHub repository and push this folder:
   ```bash
   git init
   git add .
   git commit -m "Government Schemes AI Agent"
   git branch -M main
   git remote add origin https://github.com/<your-username>/<repo-name>.git
   git push -u origin main
   ```
2. Go to share.streamlit.io → **Create app** → pick the repository, branch `main`, main file `app.py`.
3. (Optional) In **Advanced settings → Secrets**, paste:
   ```toml
   ANTHROPIC_API_KEY = "sk-ant-..."
   ```
4. Click **Deploy**.

`.gitignore` already keeps `data/` (the user database) and `.streamlit/secrets.toml` out of Git.

## About saved memory on the cloud
Memory is stored in `data/haq_memory.db`. On Streamlit Community Cloud the disk is temporary: data survives closing the browser and normal use, but is erased when the app is rebooted, redeployed or goes to sleep after inactivity. For memory that never resets, point `memory.py` at a hosted database (for example Supabase / PostgreSQL); only that one file needs to change.

## Data accuracy
Scheme rules and amounts are simplified summaries of official central-government schemes. Check each one against its official website (linked in the app) before relying on it, and add your own state's schemes in `schemes.py`. This is an independent project, not an official Government of India website.
