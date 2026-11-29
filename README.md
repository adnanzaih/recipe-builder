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

The recipe database defaults to `data/recipes.db` beside the app. Set `RECIPE_DB_PATH` to choose another local path. Keep a separate backup of this file if you want to preserve your recipes when changing computers.

For iPhone camera access, serve the app over HTTPS with a certificate trusted by the iPhone. The certificate must cover the host name or LAN IP you use from Safari. Install and trust its certificate authority on the iPhone. The certificate/key files are local and ignored by Git. If your certificate files use different paths, update the two Streamlit flags.

## Photo extraction and privacy

Recipe extraction reads only the recipe name and ingredients. When choosing photos, you can select multiple pages; they are combined into one extraction. The selected scan images are held temporarily in the Streamlit session and sent to the OpenAI API using the key configured on the host computer, with a combined 20 MB limit. They are not saved with the recipe. Review and correct the extracted text before saving. Directions, notes, a reference link, and an optional cover picture are entered by you. Cover pictures can be taken with the camera or chosen from the photo library; they are resized, stored locally in the SQLite database, and are not sent to OpenAI. Existing databases are migrated without deleting their recipes.

The app stores recipes and the API key on the home-network computer, not on the iPhone. The iPhone displays the app over your local network. The browser needs to be connected to the host whenever you use the binder. Image extraction requires an internet connection and may incur separate OpenAI API charges; a ChatGPT subscription does not include API usage.

## Content safety

Recipe text is treated as data: HTML and Markdown formatting are escaped before it is displayed, reference links must be absolute HTTP(S) URLs, and the app does not execute recipe contents. Cover images are restricted to JPEG, PNG, and WebP and re-encoded as JPEG before storage. Database queries use bound parameters. The app does not include sign-in, so keep it restricted to your trusted home network and do not expose its port to the public internet.
