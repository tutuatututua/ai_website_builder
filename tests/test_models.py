"""Tests for Pydantic domain models."""

import pytest
from app.models.design import (
    ChangeType,
    ColorPalette,
    DatabaseDesign,
    DatabaseTable,
    DesignOutput,
    DiffOutput,
    Entity,
    EntityField,
    FrontendDesign,
    BackendDesign,
    BackendModule,
    KnowledgeGraph,
    PageDesign,
    Relationship,
    TestSuite,
    Theme,
    UserJourneyMap,
)
from app.models.request import DesignRequest
from app.models.response import DesignResponse


# ── DesignRequest ────────────────────────────────────────────────────

class TestDesignRequest:
    def test_valid_request(self):
        req = DesignRequest(user_input="Build an e-commerce website with products and checkout")
        assert req.user_input.startswith("Build")
        assert req.existing_design is None

    def test_request_with_existing_design(self):
        req = DesignRequest(
            user_input="Add a wishlist page to the existing project",
            existing_design={"version": 1, "theme": {}},
        )
        assert req.existing_design is not None
        assert req.existing_design["version"] == 1

    def test_request_too_short_rejected(self):
        with pytest.raises(Exception):
            DesignRequest(user_input="short")

    def test_request_empty_rejected(self):
        with pytest.raises(Exception):
            DesignRequest(user_input="")


# ── DesignResponse ───────────────────────────────────────────────────

class TestDesignResponse:
    def test_success_response(self):
        resp = DesignResponse(success=True, design={"version": 1})
        assert resp.success is True
        assert resp.design["version"] == 1

    def test_error_response(self):
        resp = DesignResponse(success=False, error="Something went wrong")
        assert resp.success is False
        assert resp.design is None


# ── Theme ────────────────────────────────────────────────────────────

class TestTheme:
    def test_default_theme(self):
        t = Theme()
        assert t.style == "modern-minimal"
        assert t.color_palette.primary == "#1A73E8"
        assert t.typography.font_family_heading == "Inter"
        assert t.layout_rules.grid_columns == 12

    def test_custom_color_palette(self):
        palette = ColorPalette(primary="#FF0000", secondary="#00FF00")
        t = Theme(color_palette=palette)
        assert t.color_palette.primary == "#FF0000"


# ── Knowledge Graph ──────────────────────────────────────────────────

class TestKnowledgeGraph:
    def test_entity_with_fields(self):
        entity = Entity(
            name="Product",
            description="A product in the catalog",
            fields=[
                EntityField(name="id", type="int", required=True, unique=True),
                EntityField(name="name", type="string", required=True),
                EntityField(name="price", type="float"),
            ],
        )
        assert entity.name == "Product"
        assert len(entity.fields) == 3

    def test_relationship(self):
        rel = Relationship(
            from_entity="User",
            to_entity="Order",
            type="one-to-many",
            foreign_key="user_id",
        )
        assert rel.type == "one-to-many"

    def test_full_graph(self):
        graph = KnowledgeGraph(
            entities=[Entity(name="User"), Entity(name="Order")],
            relationships=[
                Relationship(from_entity="User", to_entity="Order", type="one-to-many")
            ],
        )
        assert len(graph.entities) == 2
        assert len(graph.relationships) == 1


# ── Frontend Design ──────────────────────────────────────────────────

class TestFrontendDesign:
    def test_page_design(self):
        page = PageDesign(
            name="Home",
            file="Home.html",
            description="Landing page",
            auth_required=False,
        )
        assert page.file == "Home.html"
        assert page.auth_required is False

    def test_frontend_with_pages(self):
        fd = FrontendDesign(
            pages=[
                PageDesign(name="Home", file="Home.html"),
                PageDesign(name="Products", file="Products.html"),
            ],
            routing={"Home.html": "Landing page", "Products.html": "Product catalog"},
        )
        assert len(fd.pages) == 2
        assert fd.routing["Home.html"] == "Landing page"


# ── Backend Design ───────────────────────────────────────────────────

class TestBackendDesign:
    def test_backend_module(self):
        mod = BackendModule(
            name="products",
            entity="Product",
            services=["listProducts", "getProduct", "createProduct"],
        )
        assert mod.entity == "Product"
        assert len(mod.services) == 3

    def test_backend_design(self):
        bd = BackendDesign(
            modules=[BackendModule(name="users", entity="User")],
            middleware=["cors", "auth", "rateLimit", "errorHandler"],
            auth_strategy="jwt",
        )
        assert bd.auth_strategy == "jwt"
        assert len(bd.middleware) == 4


# ── Database Design ──────────────────────────────────────────────────

class TestDatabaseDesign:
    def test_table_with_sql(self):
        table = DatabaseTable(
            name="users",
            sql="CREATE TABLE users (\n  id SERIAL PRIMARY KEY,\n  email VARCHAR(255) NOT NULL UNIQUE,\n  name VARCHAR(255)\n);",
        )
        assert table.name == "users"
        assert "PRIMARY KEY" in table.sql

    def test_foreign_key_in_sql(self):
        table = DatabaseTable(
            name="orders",
            sql="CREATE TABLE orders (\n  id SERIAL PRIMARY KEY,\n  user_id INTEGER REFERENCES users(id)\n);",
        )
        assert "REFERENCES users(id)" in table.sql

    def test_database_design(self):
        dd = DatabaseDesign(
            tables=[DatabaseTable(name="users"), DatabaseTable(name="orders")],
        )
        assert len(dd.tables) == 2


# ── DesignOutput ─────────────────────────────────────────────────────

class TestDesignOutput:
    def test_default_output(self):
        out = DesignOutput()
        assert out.version == 1
        assert out.change_type == ChangeType.NEW_PROJECT

    def test_output_json_schema(self):
        schema = DesignOutput.model_json_schema()
        assert "properties" in schema
        required_keys = {"theme", "frontend", "backend", "database", "tests"}
        assert required_keys.issubset(set(schema["properties"].keys()))


# ── DiffOutput ───────────────────────────────────────────────────────

class TestDiffOutput:
    def test_default_diff(self):
        diff = DiffOutput()
        assert diff.type == "diff"
        assert diff.version == 1
        assert diff.frontend["pages_to_add"] == []

    def test_diff_with_changes(self):
        diff = DiffOutput(
            version=2,
            change_type="add_page",
            target="Wishlist",
            frontend={
                "pages_to_add": [{"name": "Wishlist", "route": "/wishlist"}],
                "pages_to_update": [],
                "pages_to_delete": [],
            },
        )
        assert diff.version == 2
        assert len(diff.frontend["pages_to_add"]) == 1


# ── TestSuite ────────────────────────────────────────────────────────

class TestTestSuite:
    def test_empty_suite(self):
        ts = TestSuite()
        assert ts.frontend == []
        assert ts.backend == []
        assert ts.integration == []
        assert ts.database == []
