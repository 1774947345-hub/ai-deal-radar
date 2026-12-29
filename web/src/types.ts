export type CategoryKey =
  | 'activity_student'
  | 'signup_daily'
  | 'paid_deal'
  | 'api_compute'
  | 'software_promo';

export type GradeKey = 'S' | 'A' | 'B' | 'C';
export type VerifyStatus = 'official_verified' | 'community_verified' | 'unverified' | 'suspect';

export interface SourceRef {
  source_id: string;
  source_name: string;
  source_type: string;
  url: string;
  title: string;
  published_at?: string | null;
  trust_level: string;
}

export interface DealCard {
  id: string;
  title: string;
  summary: string;
  brand: string;
  category: CategoryKey;
  category_label: string;
  grade: GradeKey;
  score: number;
  region: string;
  cost_label: string;
  is_free: boolean;
  benefit: string;
  requirements: string[];
  needs_card: boolean | null;
  needs_edu: boolean | null;
  needs_kyc: boolean | null;
  needs_vpn: boolean | null;
  deadline: string | null;
  claim_steps: string[];
  risks: string[];
  tags: string[];
  official_url: string | null;
  primary_url: string;
  verify_status: VerifyStatus;
  verify_notes: string;
  price_cny: number | null;
  baseline_cny: number | null;
  discount_pct: number | null;
  sources: SourceRef[];
  source_count: number;
  first_seen_at: string;
  last_seen_at: string;
  notified_at: string | null;
  is_expired?: boolean;
  llm_processed: boolean;
}

export interface SourceStatus {
  source_id: string;
  source_name: string;
  source_type: string;
  ok: boolean;
  items_count: number;
  duration_ms: number;
  error: string | null;
  checked_at: string;
}

export interface MetaPayload {
  generated_at: string;
  total_deals: number;
  expired_count?: number;
  grade_counts: Record<GradeKey, number>;
  category_counts: Record<string, number>;
  verified_count: number;
  free_count: number;
  sources_ok: number;
  sources_total: number;
  sources: SourceStatus[];
}

export interface PriceItem {
  product_key: string;
  source_id?: string;
  channel?: 'official_region' | 'card_shop';
  app_slug: string;
  plan_slug: string;
  region_code: string;
  region_label: string;
  currency_code: string;
  source_url: string;
  latest_cny: number;
  latest_local: number;
  us_cny_price: number | null;
  discount_pct: number | null;
  min_cny: number;
  max_cny: number;
  points: { date: string; cny: number }[];
}

export interface PriceHistoryPayload {
  generated_at: string;
  official_regions?: PriceItem[];
  card_shops?: PriceItem[];
  items: PriceItem[];
}
