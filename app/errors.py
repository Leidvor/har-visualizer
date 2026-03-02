class HarError(Exception):
    """Base error for HAR related issues."""

class HarParseError(HarError):
    """Invalid JSON / cannot parse."""
    pass

class HarFormatError(HarError):
    """Valid JSON but not a HAR (missing log/entries)."""
    pass