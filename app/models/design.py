from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ChangeType(str, Enum):
    NEW_PROJECT = "new_project"
    ADD_PAGE = "add_page"
    UPDATE_PAGE = "update_page"
    DELETE_PAGE = "delete_page"
    ADD_FEATURE = "add_feature"
    UPDATE_FEATURE = "update_feature"


# ---------------------------------------------------------------------------
# Theme layer
# ---------------------------------------------------------------------------

class ColorPalette(BaseModel):
    primary: str = "#1A73E8"
    secondary: str = "#5F6368"
    accent: str = "#FBBC04"
    background: str = "#FFFFFF"
    surface: str = "#F8F9FA"
    text_primary: str = "#202124"
    text_secondary: str = "#5F6368"
    error: str = "#D93025"
    success: str = "#1E8E3E"
    warning: str = "#F9AB00"


class Typography(BaseModel):
    font_family_heading: str = "Inter"
    font_family_body: str = "Inter"
    font_size_base: str = "16px"
    font_weight_heading: int = 700
    font_weight_body: int = 400
    line_height: float = 1.5
    scale_ratio: float = 1.25


class LayoutRules(BaseModel):
    max_width: str = "1200px"
    grid_columns: int = 12
    spacing_unit: str = "8px"
    breakpoints: dict[str, str] = Field(default_factory=lambda: {
        "mobile": "320px",
        "tablet": "768px",
        "desktop": "1024px",
        "wide": "1440px",
    })
    container_padding: str = "24px"


class ThemeComponent(BaseModel):
    name: str
    variants: list[str] = Field(default_factory=list)
    props: dict[str, str] = Field(default_factory=dict)
    styles: dict[str, str] = Field(default_factory=dict)


class Theme(BaseModel):
    style: str = Field(default="modern-minimal", description="Overall design style")
    color_palette: ColorPalette = Field(default_factory=ColorPalette)
    typography: Typography = Field(default_factory=Typography)
    layout_rules: LayoutRules = Field(default_factory=LayoutRules)
    components: list[ThemeComponent] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# User journey layer
# ---------------------------------------------------------------------------

class UserPersona(BaseModel):
    name: str
    role: str
    goals: list[str] = Field(default_factory=list)
    pain_points: list[str] = Field(default_factory=list)


class JourneyStep(BaseModel):
    step_number: int
    page: str
    action: str
    expected_outcome: str
    data_involved: list[str] = Field(default_factory=list)


class UserJourney(BaseModel):
    name: str
    persona: str
    goal: str
    steps: list[JourneyStep] = Field(default_factory=list)


class UserJourneyMap(BaseModel):
    user_personas: list[UserPersona] = Field(default_factory=list)
    journeys: list[UserJourney] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Knowledge graph layer
# ---------------------------------------------------------------------------

class EntityField(BaseModel):
    name: str
    type: str
    required: bool = True
    unique: bool = False
    description: str = ""
    default: Optional[str] = None
    constraints: list[str] = Field(default_factory=list)


class Entity(BaseModel):
    name: str
    description: str = ""
    fields: list[EntityField] = Field(default_factory=list)


class Relationship(BaseModel):
    from_entity: str
    to_entity: str
    type: str = Field(description="one-to-one | one-to-many | many-to-many")
    foreign_key: str = ""
    description: str = ""


class KnowledgeGraph(BaseModel):
    entities: list[Entity] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Frontend design
# ---------------------------------------------------------------------------

class SectionSpec(BaseModel):
    name: str
    type: str
    description: str = ""
    content_hints: list[str] = Field(default_factory=list)


class NavigationLink(BaseModel):
    label: str
    target_page: str
    journey_ref: str = ""


class ApiDependency(BaseModel):
    endpoint: str
    method: str
    purpose: str


class DataDependency(BaseModel):
    entity: str
    operation: str = Field(description="create | read | update | delete")


class PageDesign(BaseModel):
    name: str
    file: str = ""
    description: str = ""
    sections: list[SectionSpec] = Field(default_factory=list)
    navigation_links: list[NavigationLink] = Field(default_factory=list)
    api_dependencies: list[ApiDependency] = Field(default_factory=list)
    data_dependencies: list[DataDependency] = Field(default_factory=list)
    layout: str = "default"
    auth_required: bool = False


class SharedSection(BaseModel):
    name: str
    type: str
    description: str = ""
    links: list[NavigationLink] = Field(default_factory=list)


class FrontendDesign(BaseModel):
    pages: list[PageDesign] = Field(default_factory=list)
    shared_sections: list[SharedSection] = Field(default_factory=list)
    theme_file: str = "frontend/theme/theme.css"
    routing: dict[str, str] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Backend design
# ---------------------------------------------------------------------------

class ApiEndpoint(BaseModel):
    path: str
    method: str
    description: str = ""
    request_body: Optional[dict] = None
    response_schema: Optional[dict] = None
    auth_required: bool = False
    rate_limited: bool = False


class BackendModule(BaseModel):
    name: str
    entity: str
    endpoints: list[ApiEndpoint] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)


class BackendDesign(BaseModel):
    modules: list[BackendModule] = Field(default_factory=list)
    middleware: list[str] = Field(default_factory=list)
    auth_strategy: str = ""
    shared_services: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Database design
# ---------------------------------------------------------------------------

class DatabaseTable(BaseModel):
    name: str
    sql: str = Field(default="", description="CREATE TABLE DDL statement")


class DatabaseDesign(BaseModel):
    tables: list[DatabaseTable] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Testing
# ---------------------------------------------------------------------------

class TestCase(BaseModel):
    name: str
    description: str = ""
    type: str = "unit"
    target: str = ""
    steps: list[str] = Field(default_factory=list)
    expected: str = ""
    priority: str = "medium"


class TestSuite(BaseModel):
    frontend: list[TestCase] = Field(default_factory=list)
    backend: list[TestCase] = Field(default_factory=list)
    integration: list[TestCase] = Field(default_factory=list)
    database: list[TestCase] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Impact analysis
# ---------------------------------------------------------------------------

class ImpactAnalysis(BaseModel):
    affected_pages: list[str] = Field(default_factory=list)
    affected_entities: list[str] = Field(default_factory=list)
    affected_apis: list[str] = Field(default_factory=list)
    affected_journeys: list[str] = Field(default_factory=list)
    theme_update_needed: bool = False
    journey_update_needed: bool = False
    graph_update_needed: bool = False


# ---------------------------------------------------------------------------
# Diff output
# ---------------------------------------------------------------------------

class DiffOutput(BaseModel):
    type: str = "diff"
    version: int = 1
    change_type: str = ""
    target: str = ""
    theme_changes: dict = Field(default_factory=dict)
    journey_changes: dict = Field(default_factory=dict)
    graph_changes: dict = Field(default_factory=dict)
    frontend: dict = Field(default_factory=lambda: {
        "pages_to_add": [],
        "pages_to_update": [],
        "pages_to_delete": [],
    })
    backend: dict = Field(default_factory=lambda: {
        "modules_to_add": [],
        "modules_to_update": [],
        "modules_to_delete": [],
    })
    database: dict = Field(default_factory=lambda: {"changes": []})


# ---------------------------------------------------------------------------
# Integration plan
# ---------------------------------------------------------------------------

class IntegrationPlan(BaseModel):
    cross_page_flows: list[dict] = Field(default_factory=list)
    shared_state: list[dict] = Field(default_factory=list)
    api_orchestration: list[dict] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Full design output
# ---------------------------------------------------------------------------

class DesignOutput(BaseModel):
    version: int = 1
    change_type: ChangeType = ChangeType.NEW_PROJECT
    theme: Theme = Field(default_factory=Theme)
    user_journey: UserJourneyMap = Field(default_factory=UserJourneyMap)
    knowledge_graph: KnowledgeGraph = Field(default_factory=KnowledgeGraph)
    frontend: FrontendDesign = Field(default_factory=FrontendDesign)
    backend: BackendDesign = Field(default_factory=BackendDesign)
    database: DatabaseDesign = Field(default_factory=DatabaseDesign)
    project_structure: list[dict] = Field(default_factory=list)
    generated_files: list[dict] = Field(default_factory=list)
    tests: dict = Field(default_factory=dict)
