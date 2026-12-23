export type NavSectionId =
  | "welcome"
  | "new_project"
  | "projects"
  | "project_workspace"
  | "ai_chat"
  | "video_studio"
  | "gadget_engine"
  | "studio_3d"
  | "electronics_studio"
  | "pcb_design"
  | "simulation_lab"
  | "firmware_lab"
  | "manufacturing_lab"
  | "agents_lab"
  | "component_library"
  | "documentation"
  | "settings";

export type ProjectStatus =
  | "concept"
  | "architecture"
  | "prototyping"
  | "validation"
  | "manufacturing_ready"
  | "archived";

export interface User {
  id: string;
  email: string;
  full_name: string;
  organization: string | null;
  phone_number: string | null;
  is_active: boolean;
  created_at: string;
}

export interface PhonePasswordResetRequestResponse {
  message: string;
  expires_in_minutes: number;
  delivery_mode: string;
  dev_otp: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: User;
}

export interface HealthStatus {
  status: string;
  app_name: string;
  tagline: string;
  version: string;
  environment: string;
  database_connected: boolean;
  database_dialect: string;
  database_message: string;
  storage_backend: string;
  ai_provider: string;
  ai_configured: boolean;
  timestamp: string;
}

export interface ProjectComponent {
  id: string;
  project_id: string;
  name: string;
  part_number: string | null;
  subsystem: string;
  quantity: number;
  notes: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface ProjectHistoryEntry {
  id: string;
  project_id: string;
  actor_id: string | null;
  event_type: string;
  module_name: string;
  summary: string;
  payload_json: Record<string, unknown>;
  created_at: string;
}

export interface ProjectSummary {
  id: string;
  owner_id: string;
  name: string;
  description: string;
  category: string;
  status: ProjectStatus;
  specifications_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  component_count: number;
  file_count: number;
}

export interface ProjectDetail extends ProjectSummary {
  architecture_json: Record<string, unknown>;
  cad_metadata_json: Record<string, unknown>;
  electronics_json: Record<string, unknown>;
  simulation_summary_json: Record<string, unknown>;
  bom_summary_json: Record<string, unknown>;
  documentation_json: Record<string, unknown>;
  components: ProjectComponent[];
  history: ProjectHistoryEntry[];
}

export interface ProjectListResponse {
  items: ProjectSummary[];
  total: number;
  categories: string[];
}

export interface ProjectFileItem {
  id: string;
  project_id: string;
  uploaded_by: string;
  original_filename: string;
  storage_backend: string;
  category: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface ProjectFileListResponse {
  items: ProjectFileItem[];
  total: number;
}

export interface AIProviderStatus {
  active_provider: string;
  configured: boolean;
  model: string | null;
  available_providers: string[];
  setup_hint: string;
}

export interface AIGenerateResponse {
  provider: string;
  model: string;
  content: string;
  usage: Record<string, unknown>;
}

export interface EngineeringModuleDescriptor {
  id: string;
  step_number: number;
  name: string;
  sidebar_label: string;
  description: string;
  status: string;
  supported_file_categories: string[];
  integration_contract: string;
  future_capabilities: string[];
}

export interface ModuleRegistryResponse {
  modules: EngineeringModuleDescriptor[];
  total: number;
  step1_foundation_status: Record<string, string>;
}

export type ExpertiseLevel = "beginner" | "intermediate" | "advanced";

export type ChatActionType =
  | "chat"
  | "explain"
  | "simplify"
  | "project_plan"
  | "technical_risks"
  | "suggest_components"
  | "compare_alternatives"
  | "review_design"
  | "missing_requirements"
  | "summarize_project"
  | "structured_analysis";

export interface AgentPlanStep {
  title: string;
  status: "pending" | "in_progress" | "done" | "failed";
}

export interface UserRelationshipItem {
  id: string;
  person_name: string;
  relation_role: string;
  how_to_address: string;
  respect_level: string;
  notes: string;
}

export interface CompanionProfileState {
  id: string;
  companion_name: string;
  boss_name: string;
  maturity_stage: number;
  maturity_label: string;
  experience_points: number;
  next_stage_xp: number | null;
  interactions_count: number;
  learned_lessons: string[];
  relationships: UserRelationshipItem[];
}

export interface AgentToolEvent {
  id: string;
  name: string;
  ok?: boolean;
  summary?: string;
  arguments?: Record<string, unknown>;
  bridge_command?: { action: string; params?: Record<string, unknown> };
}

export interface AgentTrace {
  workspace_id: string;
  plan: AgentPlanStep[];
  tool_events: AgentToolEvent[];
  files_changed: string[];
  media_files?: Array<{ path: string; action: string }>;
  has_index_html?: boolean;
  preview_token?: string | null;
  file_count?: number;
}

export interface WorkspaceFileEntry {
  path: string;
  type: "file" | "dir";
  size_bytes: number;
}

export interface WorkspaceFilesResponse {
  workspace_id: string;
  path: string;
  entries: WorkspaceFileEntry[];
  has_index_html: boolean;
  preview_token: string;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  action_type: ChatActionType | string;
  provider: string | null;
  model: string | null;
  status: string;
  usage_json: Record<string, unknown>;
  analysis_json: Record<string, unknown> & { agent_trace?: AgentTrace };
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  user_id: string;
  project_id: string | null;
  title: string;
  expertise_level: ExpertiseLevel;
  summary: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface ConversationDetail extends ConversationSummary {
  messages: ChatMessage[];
}

export interface ConversationListResponse {
  items: ConversationSummary[];
  total: number;
}

export interface ChatSendResponse {
  conversation: ConversationSummary;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
}

export type MemoryType =
  | "gadget_idea"
  | "requirement"
  | "component_selection"
  | "design_decision"
  | "budget_constraint"
  | "technical_limitation"
  | "preferred_technology"
  | "discussion_insight"
  | "progress_milestone"
  | "unresolved_problem";

export interface ProjectMemory {
  id: string;
  user_id: string;
  project_id: string;
  source_conversation_id: string | null;
  source_message_id: string | null;
  memory_type: MemoryType;
  title: string;
  content: string;
  importance: number;
  tags_json: string[];
  metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface ProjectMemoryListResponse {
  items: ProjectMemory[];
  total: number;
}

export interface ImageAttachmentInput {
  filename: string;
  mime_type: string;
  base64_data: string;
}

export interface DetectedDomain {
  domain: string;
  relevance: string;
  rationale: string;
}

export type RoadmapStageStatus = "pending" | "in_progress" | "completed" | "blocked";

export interface RoadmapStageItem {
  id: string;
  stage: string;
  title: string;
  deliverables: string[];
  domains: string[];
  verification_gate: string;
  status: RoadmapStageStatus;
}

export interface GadgetAnalysis {
  id: string;
  user_id: string;
  project_id: string | null;
  conversation_id: string | null;
  title: string;
  idea_prompt: string;
  reference_product: string;
  attachments_json: Array<Record<string, unknown>>;
  requirements_json: Record<string, unknown>;
  domains_json: DetectedDomain[];
  feasibility_json: Record<string, unknown>;
  breakdown_json: Record<string, unknown>;
  alternatives_json: Array<Record<string, unknown>>;
  roadmap_json: RoadmapStageItem[];
  provider: string | null;
  model: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
}

export interface GadgetAnalysisListResponse {
  items: GadgetAnalysis[];
  total: number;
}

export interface KnowledgeEntry {
  id: string;
  slug: string;
  entry_type: string;
  name: string;
  domain: string;
  summary: string;
  specs_json: Record<string, unknown>;
  applicable_domains_json: string[];
  source_reference: string;
  tags_json: string[];
  is_curated: boolean;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeListResponse {
  items: KnowledgeEntry[];
  total: number;
  entry_types: string[];
  domains: string[];
}

export interface CadPartTransform {
  position: [number, number, number];
  rotation: [number, number, number];
  scale: [number, number, number];
}

export interface CadPartJoint {
  type: "fixed" | "revolute" | "slider";
  axis: "x" | "y" | "z";
  min_limit: number;
  max_limit: number;
  current_value: number;
}

export interface CadPart {
  id: string;
  name: string;
  component_type: string;
  parent_id: string | null;
  layer: string;
  visible: boolean;
  transform: CadPartTransform;
  params: Record<string, unknown>;
  tolerance_mm: number;
  material_id: string;
  color: string;
  metalness: number;
  roughness: number;
  joint: CadPartJoint;
}

export interface CadLayer {
  id: string;
  name: string;
  visible: boolean;
  locked: boolean;
}

export interface CadScene {
  layers: CadLayer[];
  camera: { mode: "perspective" | "orthographic"; position: number[]; target: number[] };
  render_settings: {
    background_preset: string;
    environment_lighting: string;
    shadows: boolean;
    wireframe: boolean;
  };
  parts: CadPart[];
}

export interface CadClearanceCheck {
  part_a: string;
  part_b: string;
  status: string;
  clearance_mm: number;
  note: string;
}

export interface CadAnalysis {
  part_count: number;
  visible_part_count: number;
  bounding_box_mm: { min: number[]; max: number[]; dimensions: number[] };
  approximate_volume_mm3: number;
  approximate_surface_area_mm2: number;
  approximate_mass_g: number;
  center_of_mass_mm: number[];
  clearance_checks: CadClearanceCheck[];
  is_approximate_estimate: boolean;
  manufacturing_validated: boolean;
  engineering_note: string;
}

export interface CadDesign {
  id: string;
  user_id: string;
  project_id: string | null;
  parent_design_id: string | null;
  name: string;
  description: string;
  unit: string;
  version: number;
  scene_json: CadScene;
  analysis_json: CadAnalysis;
  generation_meta_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface CadVersion {
  id: string;
  design_id: string;
  version_number: number;
  commit_note: string;
  scene_json: CadScene;
  analysis_json: CadAnalysis;
  created_at: string;
}

export interface CadCapabilities {
  supported_export_formats: Record<string, { supported: boolean; engine: string; notes: string }>;
  external_cad_tools: Record<string, unknown>;
  external_3d_ai_providers: Record<string, { configured: boolean; env_var: string }>;
  materials: Record<string, { label: string; density_g_cm3: number; color: string; metalness: number; roughness: number }>;
  component_types: string[];
  limitations_note: string;
}

export interface ElectronicPin {
  pin: string;
  name: string;
  type: string;
  voltage: string;
}

export interface ElectronicComponent {
  id: string;
  slug: string;
  category: string;
  name: string;
  manufacturer: string;
  part_number: string;
  package: string;
  footprint: string;
  symbol_type: string;
  datasheet_url: string;
  source_reference: string;
  ratings_json: Record<string, unknown>;
  pins_json: ElectronicPin[];
  is_curated: boolean;
  created_at: string;
}

export interface SchematicNode {
  id: string;
  refdes: string;
  name: string;
  category: string;
  symbol_type: string;
  value: string;
  package: string;
  footprint: string;
  x: number;
  y: number;
  rotation?: number;
  pins: ElectronicPin[];
  ratings?: Record<string, unknown>;
}

export interface SchematicWire {
  id: string;
  from_node: string;
  from_pin: string;
  to_node: string;
  to_pin: string;
  net_name: string;
  signal_type: string;
  voltage_v?: number;
}

export interface CircuitDesign {
  id: string;
  user_id: string;
  project_id: string | null;
  name: string;
  description: string;
  version: number;
  schematic_json: { nodes: SchematicNode[]; wires: SchematicWire[]; notes?: string };
  pcb_json: Record<string, unknown>;
  erc_drc_json: Record<string, unknown>;
  power_safety_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface CalculationResponse {
  calculator: string;
  formula: string;
  results: Record<string, number | string>;
  units: Record<string, string>;
  assumptions: string[];
  warnings: string[];
  result_type: string;
}

export interface DatasheetDocument {
  id: string;
  user_id: string;
  project_id: string | null;
  project_file_id: string | null;
  component_id: string | null;
  filename: string;
  page_count: number;
  extracted_specs_json: Array<{ spec_name: string; value: string; page_number: number; excerpt: string }>;
  pages_text_json: Array<{ page_number: number; text: string }>;
  created_at: string;
}

export interface PcbCapabilities {
  kicad_cli_installed: boolean;
  kicad_cli_path: string | null;
  supported_exports: Record<string, { supported: boolean; engine: string }>;
  engineering_checks_support: Record<string, unknown>;
}

export type SimulationDomain =
  | "electronics"
  | "mechanical"
  | "thermal"
  | "robotics"
  | "motion_physics"
  | "environmental";

export interface SimulationSubtypePreset {
  id: string;
  label: string;
  default_inputs: Record<string, unknown>;
}

export interface SimulationCapabilities {
  built_in_runtime: {
    numpy: string;
    scipy: string;
    solvers_ready: boolean;
  };
  external_tools: Record<string, { installed: boolean; path: string | null }>;
  implementation_matrix: Array<{
    domain: string;
    genuinely_implemented: string;
    externally_integrated: string;
    notes: string;
  }>;
  materials: Array<Record<string, unknown> & { id: string; name: string }>;
  domains: Record<
    SimulationDomain,
    {
      label: string;
      built_in_solver: string;
      external_tools: string[];
      subtypes: SimulationSubtypePreset[];
    }
  >;
}

export interface SimulationReport {
  summary: string;
  input_assumptions: Record<string, unknown>;
  solver_information: Record<string, unknown>;
  results: Record<string, unknown>;
  warnings: string[];
  failed_conditions: string[];
  recommended_design_changes: string[];
}

export interface SimulationRun {
  id: string;
  user_id: string;
  project_id: string | null;
  cad_design_id: string | null;
  cad_version: number | null;
  circuit_design_id: string | null;
  circuit_version: number | null;
  name: string;
  domain: SimulationDomain;
  simulation_type: string;
  requested_engine: string;
  actual_solver: string;
  execution_mode: string;
  ran_real_solver: boolean;
  status: string;
  progress_pct: number;
  cancel_requested: boolean;
  inputs_json: Record<string, unknown>;
  assumptions_json: Record<string, unknown>;
  results_json: {
    metrics?: Record<string, unknown>;
    series?: Array<Record<string, unknown>>;
    netlist_preview?: string;
    raw_stdout?: string;
  };
  report_json: SimulationReport;
  logs_json: Array<{ step: string | number; message: string; code?: string }>;
  artifacts_json: Record<string, string>;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number | null;
  created_at: string;
  updated_at: string;
}

export interface SimulationCompareResult {
  runs: SimulationRun[];
  metric_comparison: Array<{ metric: string; values: Record<string, unknown> }>;
  ai_comparison: string | null;
  ai_used: boolean;
}

export interface FirmwareBoardDef {
  id: string;
  name: string;
  family?: string;
  mcu: string;
  clock_mhz?: number;
  logic_v: number;
  flash_kb: number;
  sram_kb: number;
  psram_kb?: number;
  frameworks: string[];
  protocols: string[];
  input_only_pins: number[];
  restricted_flash_pins: number[];
  boot_strap_pins?: number[];
  default_pins: Record<string, number>;
  platformio_board?: string;
  arduino_fqbn?: string;
  required_tools: string[];
  notes: string;
}

export interface FirmwareCapabilities {
  tools: Record<
    string,
    {
      installed: boolean;
      runnable?: boolean;
      path: string | null;
      version?: string | null;
      error?: string | null;
    }
  >;
  serial_ports: Array<{ port: string; device: string; source: string }>;
  physical_device_detected: boolean;
  boards: FirmwareBoardDef[];
  supported_frameworks: Array<{ id: string; label: string }>;
  install_notes: Record<string, string>;
}

export interface FirmwareFileEntry {
  path: string;
  language: string;
  content: string;
}

export interface FirmwareProject {
  id: string;
  user_id: string;
  project_id: string | null;
  circuit_design_id: string | null;
  name: string;
  description: string;
  board_id: string;
  framework: string;
  version: string;
  port_name: string;
  files_json: FirmwareFileEntry[];
  settings_json: Record<string, unknown>;
  build_logs_json: {
    build_status?: string;
    compiler_used?: string;
    target_binary_produced?: boolean;
    toolchain_note?: string;
    dependencies?: string[];
    errors?: Array<{ file: string; line: number; rule: string; message: string }>;
    warnings?: Array<{ file: string; line: number; rule: string; message: string }>;
    memory_usage?: {
      measurement_mode: string;
      estimated_flash_bytes: number;
      flash_capacity_bytes: number;
      flash_pct: number;
      estimated_ram_bytes: number;
      ram_capacity_bytes: number;
      ram_pct: number;
    };
    logs?: string[];
  };
  comm_config_json: {
    active_protocol?: string;
    connection_status?: string;
    supported_protocols?: string[];
    logs?: Array<{
      timestamp: string;
      protocol: string;
      status: string;
      supported_on_board: boolean;
      target: string;
      pin_profile?: Record<string, unknown>;
      message: string;
    }>;
  };
  companion_app_json: {
    platform?: string;
    device_name?: string;
    features?: string[];
    entry_file?: string;
    code?: string;
    syntax_checked?: boolean;
    deployable?: boolean;
    validation_status?: string;
  };
  tinyml_config_json: {
    task_type?: string;
    quantization?: string;
    estimated_weights_flash_kb?: number;
    estimated_tensor_arena_ram_kb?: number;
    tflite_micro_runtime_ram_kb?: number;
    total_estimated_ram_kb?: number;
    total_estimated_flash_kb?: number;
    board_sram_kb?: number;
    board_psram_kb?: number;
    board_flash_kb?: number;
    fits_on_mcu?: boolean;
    estimated_latency_ms?: number;
    hardware_requirements?: string;
    cpp_snippet?: string;
    status_note?: string;
    acceleration_backend?: string;
  };
  ota_manifest_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface FirmwareLocalDiagnostics {
  board: string;
  framework: string;
  architecture_review: string[];
  error_explanations: string[];
  serial_log_analysis: string[];
  findings: Array<{ file?: string; line?: number; rule?: string; severity?: string; category?: string; message: string }>;
  memory_and_power: {
    flash_pct: number;
    ram_pct: number;
    logic_voltage_v: number;
    low_power_ready: boolean;
    recommendation: string;
  };
  suggested_debug_steps: string[];
}

export interface FirmwareRelease {
  id: string;
  firmware_project_id: string;
  user_id: string;
  version: string;
  changelog: string;
  build_status: string;
  target_binary_produced: boolean;
  artifact_sha256: string;
  hmac_signature: string;
  estimated_flash_bytes: number;
  estimated_ram_bytes: number;
  manifest_json: Record<string, unknown>;
  created_at: string;
}

export interface ManufacturingMaterial {
  id: string;
  name: string;
  category: string;
  density_g_cm3: number;
  tensile_strength_mpa: number;
  hdt_c: number;
  methods: string[];
  pros: string;
  limitations: string;
  source_reference: string;
}

export interface ManufacturingMethod {
  id: string;
  name: string;
  min_wall_mm: number;
  typical_tolerance_mm: number;
  ideal_qty_min: number;
  ideal_qty_max: number;
  setup_nre_usd: number;
  appropriate_when: string;
  limitations: string;
}

export interface ManufacturingCapabilities {
  slicers: Record<string, { installed: boolean; path: string | null }>;
  currencies: Record<string, { rate: number; symbol: string; note: string }>;
  materials: ManufacturingMaterial[];
  methods: ManufacturingMethod[];
  printer_profiles: Record<string, { name: string; type: string; bed_mm: number[]; speed_mm3_s: number }>;
}

export interface SupplierCatalogItem {
  id: string;
  user_id?: string | null;
  supplier_name: string;
  product_name: string;
  manufacturer: string;
  manufacturer_part_number: string;
  category: string;
  unit_price: number | null;
  currency: string;
  price_verified: boolean;
  moq: number;
  lead_time_days: number | null;
  availability_status: string;
  datasheet_url: string;
  product_url: string;
  last_verified_at: string | null;
  is_curated_reference: boolean;
  notes: string;
}

export interface BomItem {
  id?: string;
  part_number: string;
  component_name: string;
  description: string;
  category: string;
  quantity: number;
  manufacturer: string;
  supplier: string;
  unit_price: number;
  total_price: number;
  price_status: "estimated" | "verified";
  currency: string;
  datasheet_url: string;
  availability: string;
  alternative_parts: string[];
}

export interface ManufacturingPlan {
  id: string;
  user_id: string;
  project_id: string | null;
  cad_design_id: string | null;
  circuit_design_id: string | null;
  name: string;
  description: string;
  currency: string;
  production_quantity: number;
  primary_method: string;
  enclosure_material: string;
  bom_items_json: BomItem[];
  cost_breakdown_json: Record<string, unknown>;
  dfm_report_json: {
    overall_status?: string;
    geometry_analyzed?: boolean;
    checks?: Array<{ check: string; status: string; detail: string }>;
    recommended_method?: string;
  };
  print_3d_json: Record<string, unknown>;
  documentation_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface AgentDefinition {
  id: string;
  name: string;
  role: string;
  responsibility: string;
  stage_order: number;
  allowed_tools: string[];
  input_schema: Record<string, string>;
  output_schema: Record<string, string>;
  approval_required_actions: string[];
}

export interface AgentTaskItem {
  id: string;
  run_id: string;
  project_id: string;
  agent_id: string;
  title: string;
  stage_order: number;
  depends_on_json: string[];
  status: string;
  attempts: number;
  max_retries: number;
  allowed_tools_json: string[];
  tools_called_json: string[];
  input_json: Record<string, unknown>;
  output_json: Record<string, unknown>;
  error_message: string;
  duration_ms: number;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface AgentMessageItem {
  id: string;
  run_id: string;
  task_id: string | null;
  project_id: string;
  source_agent: string;
  target_agent: string;
  message_type: string;
  context_json: Record<string, unknown>;
  input_data_json: Record<string, unknown>;
  output_data_json: Record<string, unknown>;
  status: string;
  created_at: string;
}

export interface AgentApprovalItem {
  id: string;
  run_id: string;
  task_id: string | null;
  project_id: string;
  requesting_agent: string;
  action_type: string;
  title: string;
  description: string;
  payload_json: Record<string, unknown>;
  status: string;
  decision_note: string;
  decided_by: string | null;
  decided_at: string | null;
  created_at: string;
}

export interface AgentAuditLogItem {
  id: string;
  run_id: string | null;
  task_id: string | null;
  project_id: string;
  agent_id: string;
  event_type: string;
  tool_name: string;
  allowed: boolean;
  api_tokens: number;
  details_json: Record<string, unknown>;
  created_at: string;
}

export interface AgentConflictItem {
  id: string;
  severity: string;
  involved_agents: string[];
  title: string;
  detail: string;
  alternatives: string[];
  requires_user_decision: boolean;
}

export interface AgentWorkflowRun {
  id: string;
  user_id: string;
  project_id: string;
  goal: string;
  archetype: string;
  status: string;
  execution_mode: string;
  max_retries: number;
  timeout_seconds: number;
  api_calls_used: number;
  tokens_used: number;
  cancel_requested: boolean;
  constraints_json: Record<string, unknown>;
  summary_report_json: Record<string, unknown>;
  conflicts_json: AgentConflictItem[];
  timeline_json: Array<{ stage: number; mode: string; agents: string[]; status: string }>;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface AgentWorkflowRunDetail extends AgentWorkflowRun {
  tasks: AgentTaskItem[];
  messages: AgentMessageItem[];
  approvals: AgentApprovalItem[];
  audit_logs: AgentAuditLogItem[];
}

export interface ProjectWorkflowStage {
  id: string;
  order: number;
  title: string;
  module: string;
  status: "completed" | "skipped" | "in_progress" | "pending";
  note?: string;
}

export interface ProjectCheckpoint {
  id: string;
  label: string;
  created_at: string;
  sha256: string;
  snapshot: Record<string, unknown>;
}

export interface ProjectDashboard {
  project_id: string;
  name: string;
  description: string;
  category: string;
  status: string;
  current_stage: ProjectWorkflowStage;
  completion_pct: number;
  workflow_stages: ProjectWorkflowStage[];
  requirements: Record<string, unknown>;
  summary_counts: Record<string, number>;
  modules: {
    cad_designs: Array<{ id: string; name: string; version: number }>;
    circuits: Array<{ id: string; name: string; version: number; erc?: string }>;
    simulations: Array<{ id: string; name: string; domain: string; status: string }>;
    firmware_projects: Array<{ id: string; name: string; board_id: string; build_status?: string }>;
    manufacturing_plans: Array<{ id: string; name: string; currency: string; qty: number; total_cost?: number }>;
    agent_runs: Array<{ id: string; archetype: string; status: string; conflicts: number }>;
    pending_approvals: Array<{ id: string; run_id: string; title: string; action_type: string }>;
  };
  checkpoints: ProjectCheckpoint[];
  documentation_dossier_md: string;
}

export interface SystemMonitoringReport {
  service_health: {
    status: string;
    database_connected: boolean;
    database_dialect: string;
    database_message: string;
    ai_provider: string;
    ai_configured: boolean;
    storage_backend: string;
    user_storage_bytes: number;
    user_file_count: number;
  };
  recent_api_errors: Array<{
    timestamp: string;
    source: string;
    code: string;
    status_code: number;
    path: string;
    message: string;
  }>;
  failed_simulations: Array<{ id: string; name: string; domain: string; error: string }>;
  failed_agent_tasks: Array<{ id: string; agent_id: string; title: string; error: string }>;
}
