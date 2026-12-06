"""Constants that describe the demonstration business.

Kept in one place so the seed script and the analytics responses cannot disagree
about which company the synthetic dataset represents.
"""

from __future__ import annotations

from typing import Final

#: Fictional retailer used by the demonstration dataset.
COMPANY_NAME: Final = "NovaMart"

#: Reserved documentation domain (RFC 2606); every seeded address is fictional.
COMPANY_EMAIL_DOMAIN: Final = "novamart.example"
