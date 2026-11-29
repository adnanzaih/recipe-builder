# Recipe Binder

A self-hosted Streamlit recipe binder. Recipes are kept in a local SQLite database on the computer running Streamlit. The collection shows compact recipe cards; click a recipe name to open its complete details. From an iPhone on the same home Wi-Fi, open the app in Safari and use **Share → Add to Home Screen** for a home-screen shortcut.

## Run on your home-network computer

Python 3.10 or later is recommended.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:OPENAI_API_KEY = "your OpenAI API key"
$env:OPENAI_MODEL = "gpt-4o-mini"
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.sslCertFile .streamlit/dev-cert.pem --server.sslKeyFile .streamlit/dev-key.pem
```

Alternatively, create `.streamlit/secrets.toml`:

```toml
OPENAI_API_KEY = "your OpenAI API key"
OPENAI_MODEL = "gpt-4o-mini"
```

On the iPhone, visit `https://<home-computer-LAN-IP>:8501` while connected to the same Wi-Fi. Allow the host computer's firewall to accept connections on port 8501 from your private home network. Keep the computer and Streamlit process running while using the app. Do not expose this port to the public internet.

To share a recipe from iPhone, open its details, tap **Share recipe**, then choose **Messages** from the iOS share sheet. The recipe text is prefilled; select recipients and send it yourself. This requires a browser that supports Web Share, such as Safari on a current iPhone, over HTTPS.

The recipe database defaults to `data/recipes.db` beside the app. Set `RECIPE_DB_PATH` to choose another local path. Keep a separate backup of this file if you want to preserve your recipes when changing computers.

For iPhone camera access, serve the app over HTTPS with a certificate trusted by the iPhone. The certificate must cover the host name or LAN IP you use from Safari. Install and trust its certificate authority on the iPhone. The certificate/key files are local and ignored by Git. If your certificate files use different paths, update the two Streamlit flags.

## Access and accounts

Authentication is disabled; no account or setup token is needed. Existing records in the `users` table are left in the database but are not used to restrict access. Anyone who can reach the app can view, add, edit, or delete recipes. If the app is reachable through a public hostname, protect it with access controls on the reverse proxy or a VPN.

## Photo extraction and privacy

Recipe extraction reads the recipe name, ingredients, and any visible directions or steps. When choosing photos, you can select multiple pages; they are combined into one extraction. The selected scan images are held temporarily in the Streamlit session and sent to the OpenAI API using the key configured on the host computer, with a combined 20 MB limit. They are not saved with the recipe. Review and correct the extracted text before saving; unclear or missing directions are not guessed. Notes, a reference link, and an optional cover picture are entered by you. Cover pictures can be taken with the camera or chosen from the photo library; they are resized, stored locally in the SQLite database, and are not sent to OpenAI. Existing databases are migrated without deleting their recipes.

The app stores recipes and the API key on the home-network computer, not on the iPhone. The iPhone displays the app over your local network. The browser needs to be connected to the host whenever you use the binder. Image extraction requires an internet connection and may incur separate OpenAI API charges; a ChatGPT subscription does not include API usage.

## Content safety

Recipe text is treated as data: HTML and Markdown formatting are escaped before it is displayed, reference links must be absolute HTTP(S) URLs, and the app does not execute recipe contents. Cover images are restricted to JPEG, PNG, and WebP and re-encoded as JPEG before storage. Database queries use bound parameters. Use HTTPS for remote access and keep the Streamlit port restricted to your reverse proxy or trusted network.
