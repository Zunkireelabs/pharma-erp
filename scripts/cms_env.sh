# Settings of the local demo site "CMS Construction". `source scripts/cms_env.sh` (from anywhere in the repo root). No passwords here.
export ERP_BASE=http://127.0.0.1:8081
export SITE=cms
export CONTAINER=pharma-erp-backend-1
export TENANT_COMPANY="CMS Construction"
export TENANT_ABBR=CMSC
export TENANT_PREFIX=""   # owner: the demo must look real, so no TEST- names (this site only)
export TENANT_DEMO=0
export START_PAGE_URL=http://127.0.0.1:8090   # the shared "business name" page the sign-in page links back to (live: https://erp.zunkireelabs.com)
export SHOP_ADDRESS="-"   # never empty: empty falls back to .env (the real shop's address); "-" means no address
export SELLING_MANIFEST="$HOME/tenant-manifests/cms-selling.json"
export PURCHASING_MANIFEST="$HOME/tenant-manifests/cms-purchasing.json"
export FY_MANIFEST="$HOME/tenant-manifests/cms-fy.json"
unset ERP_HOST

# docker compose with all four files (leave one out and the branding image is dropped)
dc() {
  docker compose --env-file .env -p pharma-erp -f frappe_docker/pwd.yml -f frappe_docker/pos-patch.override.yml \
    -f frappe_docker/branding-app.override.yml -f docker-compose.cms.yml "$@"
}
