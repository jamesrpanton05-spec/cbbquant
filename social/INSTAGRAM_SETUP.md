# Connect CBBQuant's Instagram (one time, ~15 minutes)

You'll create a **permanent ("never expires") token** that only this repo uses. Never paste it into chat.

## 1. Make the Instagram account a professional account linked to a Facebook Page
1. Instagram app → **Settings → Account type and tools → Switch to professional account → Business**.
2. If you don't have one, create a Facebook Page named **CBBQuant** (facebook.com/pages/create).
3. Instagram → **Settings → Accounts Center** → connect the CBBQuant Facebook Page.

## 2. Create a Meta app
1. Go to **developers.facebook.com → My Apps → Create App**. Choose a **Business** app type, name it `CBBQuant Publisher`, and connect it to your business portfolio (create one when asked).
2. In the app dashboard, add the **Instagram** product (Instagram API with Facebook Login).
3. Copy **App ID** and **App Secret** from **App settings → Basic** (optional, for automatic token-expiry monitoring).

## 3. Generate a permanent token (System User)
1. **business.facebook.com → Settings → Accounts → Pages / Instagram accounts**: make sure the CBBQuant Page and Instagram account are listed.
2. **Settings → Users → System users → Add** → name `cbbquant-bot`, role **Admin**.
3. **Assign assets**: the CBBQuant Page (full control) and the Instagram account (full control).
4. **Generate new token** → app `CBBQuant Publisher` → expiration **Never** → permissions:
   `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`, `business_management`.
5. Copy the token (it is shown once).

## 4. Add it to GitHub (secure)
Repo **jamesrpanton05-spec/cbbquant → Settings → Secrets and variables → Actions → New repository secret**:

| Name | Value | Required |
|---|---|---|
| `IG_ACCESS_TOKEN` | the token from step 3 | yes |
| `META_APP_ID` | App ID | optional (expiry monitoring) |
| `META_APP_SECRET` | App Secret | optional (expiry monitoring) |

Your Instagram account ID is discovered automatically from the token.

## 5. Test
**Actions → Instagram connection test → Run workflow**: leave the box blank to verify the connection; enter a post id
(e.g. `2026-12-04/the-quant-pick-uconn-illinois`) to publish one real carousel. Or just tell Claude it's connected.

## Controls
* Kill switch: **Settings → Secrets and variables → Actions → Variables → `PUBLISHING_KILL_SWITCH` = `1`** stops all posting instantly.
* `social/config.json` → `auto_publish` (true = routine posts go out on schedule; flagged posts always need the **approved** label).
