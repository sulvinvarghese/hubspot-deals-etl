"""
API Validation Schemas (Marshmallow)
Validates all incoming request bodies for the HubSpot Deals ETL service.
"""

from marshmallow import Schema, fields, validate


class AuthSchema(Schema):
    """HubSpot Private App access token authentication."""
    accessToken = fields.Str(
        required=True,
        validate=validate.Length(min=10),
        error_messages={"required": "accessToken is required"},
    )


class FiltersSchema(Schema):
    """Optional extraction filters."""
    properties = fields.List(fields.Str(), load_default=[])
    include_archived = fields.Bool(load_default=False)
    checkpoint_every_pages = fields.Int(
        load_default=10,
        validate=validate.Range(min=1, max=100),
    )


class ScanConfigSchema(Schema):
    """Inner config object for scan start requests."""
    scanId = fields.Str(load_default=None)
    organizationId = fields.Str(
        required=True,
        validate=validate.Length(min=1),
        error_messages={"required": "organizationId is required"},
    )
    type = fields.List(fields.Str(), load_default=["deals"])
    auth = fields.Nested(AuthSchema, required=True)
    filters = fields.Nested(FiltersSchema, load_default={})


class ScanStartSchema(Schema):
    """Top-level schema for POST /scan/start."""
    config = fields.Nested(ScanConfigSchema, required=True)


class PaginationSchema(Schema):
    """Query param pagination schema."""
    page = fields.Int(load_default=1, validate=validate.Range(min=1))
    per_page = fields.Int(
        load_default=20,
        validate=validate.Range(min=1, max=500)
    )