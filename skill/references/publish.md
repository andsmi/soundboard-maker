# Where boards get published

**Default: nowhere.** With no publish place saved, `sb publish` leaves the page in the board's folder on this computer. Only publish films you have the rights to: public domain, your own footage, or licensed clips.

The result is one HTML file (about 5 to 20 MB) with everything inside, so any place that serves a file works. `{slug}` and `{file}` are filled in.

- **Folder** (a web folder, or just a place to keep it): `sb set-publish folder ~/Sites/soundboards --url "https://example.com/{slug}.html"`. Leave `--url` off if it is not on the web.
- **S3 or anything compatible** (AWS, Cloudflare R2, Backblaze, MinIO), using the user's own `aws` login: `sb set-publish s3 my-bucket --key "{slug}.html" --endpoint https://... --profile name --url "https://files.example.com/{slug}.html"`
- **Any command**: `sb set-publish command --url "https://.../{slug}.html" -- some-uploader "{file}" "{slug}.html"`. It runs without a shell. Use this for Netlify, Cloudflare Pages, scp and private upload scripts.

## A quick link, without a website

The user drops the packed file on a page in their browser. Checked December 2026; look again if something does not match.

| | [Cloudflare Drop](https://www.cloudflare.com/drop/) | [Netlify Drop](https://docs.netlify.com/start/get-started-with-drop/) |
|---|---|---|
| Takes | One `.html` file with any name, a folder or a zip | A folder: put the board in it as `index.html` |
| Without an account | Live for 60 minutes, open to anyone with the link | Behind a temporary password until claimed |
| To keep it | Press Claim, then sign in or make a free account | Sign in or sign up to claim it; who can see it then depends on the plan |
| Size | 25 MB per file, the limit for Cloudflare's static files | Files over 10 MB may get stuck |

A board dropped as one file has a title and description in link previews, but no picture, because the picture has to sit beside the page at a known address.

GitHub Pages is a good permanent home for boards that are fine to be public: put the packed file in a public repo and turn Pages on in its settings.

## Notes

Do not put passwords or keys in the command: the setup file is plain text. Use the tool's own login.

If the link still shows the old page after publishing, the host is caching it: purge that address or publish under a new slug. Checking a link before the first upload can make some caches remember "not found".
