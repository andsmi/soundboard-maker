# Where boards get published

**Default: nowhere.** With no publish place saved, `sb publish` leaves the page in the board's folder on this computer. Only publish films you have the rights to: public domain, your own footage, or licensed clips.

The result is one HTML file (about 5 to 20 MB) with everything inside, so any place that serves a file works. `{slug}` and `{file}` are filled in.

- **Folder** (a web folder, or just a place to keep it): `sb set-publish folder ~/Sites/soundboards --url "https://example.com/{slug}.html"`. Leave `--url` off if it is not on the web.
- **S3 or anything compatible** (AWS, Cloudflare R2, Backblaze, MinIO), using the user's own `aws` login: `sb set-publish s3 my-bucket --key "{slug}.html" --endpoint https://... --profile name --url "https://files.example.com/{slug}.html"`
- **Any command**: `sb set-publish command --url "https://.../{slug}.html" -- some-uploader "{file}" "{slug}.html"`. It runs without a shell. Use this for Netlify, Cloudflare Pages, scp and private upload scripts.

Do not put passwords or keys in the command: the setup file is plain text. Use the tool's own login.

If the link still shows the old page after publishing, the host is caching it: purge that address or publish under a new slug. Checking a link before the first upload can make some caches remember "not found".
