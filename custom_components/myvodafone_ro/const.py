"""Constants for the MyVodafone România integration."""

from datetime import timedelta

DOMAIN = "myvodafone_ro"
MANUFACTURER = "Vodafone România"

CONF_ACCESS_TOKEN = "access_token"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_TOKENS = "tokens"

DEFAULT_SCAN_INTERVAL = timedelta(minutes=30)
CONF_SCAN_INTERVAL_MIN = "scan_interval_minutes"

API_BASE = "https://authprime.vodafone.ro"
SSO_CLIENT = "shopcbuweb"

URL_REFRESH = f"{API_BASE}/dxl-aws-sso/refresh/{SSO_CLIENT}"
URL_USERINFO = f"{API_BASE}/dxl-shop-cbu-customer/userinfo"
URL_CONTACT_ROLES = f"{API_BASE}/dxl-identity-selector/contact-roles?skipCache=true"
URL_BAN_PRODUCTS = f"{API_BASE}/dxl-ban-hierarchy/products/ecare"
URL_PRODUCT_INVENTORY = f"{API_BASE}/dxl-nb-product-inventory/product"
URL_SERVICE_QUOTA = f"{API_BASE}/dxl-mva-products-services-js/api/v2/serviceQuota"
URL_CUSTOMER_BILL = f"{API_BASE}/dxl-ebill/api/customerBill"
