export interface User {
  id: string;
  email: string;
  username: string;
  full_name?: string;
  role_name: string;
  department_id?: string;
  is_active: boolean;
  is_verified: boolean;
}

export interface Department {
  id: string;
  name: string;
  code?: string;
  description?: string;
  parent_department_id?: string;
  is_active: boolean;
}

export interface Template {
  id: string;
  name: string;
  code: string;
  description?: string;
  category?: string;
  is_active: boolean;
}

export interface Stats {
  total_users: number;
  total_templates: number;
  total_documents: number;
  total_departments: number;
}

export interface OutlineHeading {
  level: number;
  text: string;
}

export interface DocumentSummary {
  id: string;
  title: string;
  status: string;
  review_status?: string;
  source_type: 'paste' | 'upload' | string;
  template_id?: string | null;
  template_version_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentDetail extends DocumentSummary {
  content?: string | null;
  outline: OutlineHeading[];
  character_count: number;
  word_count: number;
  warnings: string[];
}

export type SectionStatus = 'mapped' | 'missing' | 'filled' | 'skipped';

export interface MappedSection {
  section_key: string;
  title: string;
  description?: string | null;
  is_required: boolean;
  order_index: number;
  status: SectionStatus;
  content?: string | null;
  confidence?: 'high' | 'medium' | 'low' | null;
  evidence: string[];
  evidence_verified?: boolean | null;
}

export interface DocumentSections {
  document_id: string;
  template_id?: string | null;
  template_version_id?: string | null;
  sections: MappedSection[];
  missing_required: string[];
  missing_optional: string[];
  unmapped_content: string[];
  ready_for_generation: boolean;
  model?: string | null;
  usage?: { input_tokens: number; output_tokens: number } | null;
  warnings: string[];
}

export interface DocumentVersion {
  version_number: number;
  file_name: string;
  pdf_file_name?: string;
  size_bytes: number;
  section_count: number;
  created_at: string;
}

export interface ReviewRecord {
  id: string;
  document_id: string;
  reviewer_id: string;
  version_id?: string | null;
  status: 'pending' | 'approved' | 'rejected' | 'changes_requested';
  comment?: string | null;
  reviewed_at?: string | null;
  created_at: string;
}
