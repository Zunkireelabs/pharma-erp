# Start page (erp.zunkireelabs.com)
One static page: type the organization name, go to that business's own address. Unknown name shows only "Organization not found"; the list is never shown.
- Add a business: one line in `businesses.json`: `"nexa": "https://nexa.erp.zunkireelabs.com"` (lowercase name, full https address; commas between lines).
- Check the lookup rules: `node start_page/lookup.test.js` (must print `lookup ok`).
- Serve: `erp.zunkireelabs.com`, `index.html` is the entry. No build step. `fetch` needs http(s), so it does not work from a double-clicked file.
- The list is public (anyone can read `businesses.json`): put only names and addresses in it, nothing else. Served by the `start-page` service in `docker-compose.yml` (nginx, read-only mount); the deploy brings it up. Everything in this folder is public.
