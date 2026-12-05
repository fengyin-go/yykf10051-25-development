/** 芯样交接视图接口：时间线、并排看板、编码追查、领取凭证与核验。 */
import { request } from './client'

export interface HandoverSeal {
  seal_code: string
  label: string
  kind: string
  new_code?: string | null
  issued_at: string
  active: boolean
  note?: string
}

export interface HandoverSignature {
  role: string
  name: string
  signed_at: string
}

export interface HandoverReceipt {
  receipt_id: string
  voucher_no: string
  source_code: string
  bag_id: string
  point_id: string | null
  receiver_signer: string
  receiver_role: string
  handover_signer: string
  handover_role: string
  issued_at: string
  signed_at: string
  status: string
  signatures: HandoverSignature[]
  remark?: string
  material_synced?: boolean
  material_no?: string | null
  material_sync_error?: string
}

export interface HandoverBag {
  bag_id: string
  bag_label: string
  physical_code: string
  source_code: string
  batch_no?: string
  sampling_location: string
  diameter?: string
  seals: HandoverSeal[]
  code_aliases: string[]
  aliases: { code: string; kind: string }[]
  review: { status: string; reviewer: string; reviewed_at: string; conclusion: string }
  status: string
  current_receipt_id: string | null
  destination_point_id: string | null
  destination_point_name?: string | null
  planned_point_id?: string | null
  owner: string
  reroute_basis_id?: string
  current_receipt?: HandoverReceipt | null
}

export interface HandoverEvent {
  event_id: string
  time: string
  kind: string
  kind_label: string
  title: string
  source_code: string
  bag_id: string | null
  bag_label: string | null
  destination: string
  owner: string
  actor: string
  detail?: string
  voucher_no?: string
  request_id?: string
  basis_id?: string
  point_id?: string
}

export interface HandoverRequest {
  request_id: string
  batch_no?: string
  source_code: string
  bag_id: string
  point_id: string
  purpose: string
  applicant: string
  contact?: string
  registered_at: string
  status: string
  initial?: boolean
  note?: string
  receipt_id?: string
  delivered_at?: string
}

export interface HandoverBasis {
  basis_id: string
  type: string
  document?: string
  source_code: string
  bag_id: string
  from_point_id?: string
  to_point_id?: string
  from_point_name?: string
  to_point_name?: string
  reason: string
  operator: string
  created_at: string
  visible_to?: string[]
}

export interface HandoverPoint {
  point_id: string
  name: string
  short_name: string
  kind: string
  contact: string
  qualified: boolean
  role: string
}

export interface HandoverState {
  version: number
  source_cases: {
    source_code: string
    core_no: string
    batch_no: string
    name: string
    sampling_location: string
    sampling_point: string
    sampler: string
    sampled_at: string
    note?: string
  }[]
  points: HandoverPoint[]
  bags: HandoverBag[]
  events: HandoverEvent[]
  requests: HandoverRequest[]
  basis: HandoverBasis[]
  receipts: HandoverReceipt[]
  counters: Record<string, number>
}

export interface BoardColumn {
  point_id: string
  point_name: string
  short_name: string
  kind: string
  contact: string
  qualified: boolean
  role: string
  todos: HandoverRequest[]
  active_todo_count: number
  records: HandoverBag[]
  basis: HandoverBasis[]
}

export interface BoardResult {
  ok: boolean
  source_code: string
  source: HandoverState['source_cases'][number] | null
  columns: BoardColumn[]
  same_source: {
    source_code: string
    batch_no: string | null
    physical_bag_count: number
    bags: HandoverBag[]
    active_request_count: number
    current_receipt_count: number
    ownership_conflict: boolean
  }
  summary: {
    bag_total: number
    signed_bag_total: number
    pending_request_total: number
    point_total: number
  }
}

export interface TimelineResult {
  ok: boolean
  source_code: string
  items: HandoverEvent[]
  message?: string
}

export interface ResolveResult {
  ok: boolean
  query: string
  resolved: 'source' | 'bag' | 'voucher'
  source_code: string
  source?: HandoverState['source_cases'][number]
  bags?: HandoverBag[]
  physical_bag_count?: number
  bag?: HandoverBag
  current_receipt?: HandoverReceipt | null
  receipt?: HandoverReceipt
  delivery?: {
    delivered: boolean
    voucher_no?: string
    point_id?: string
    point_name?: string | null
    receiver_signer?: string
    handover_signer?: string
    signed_at?: string
    sampling_location?: string
  } | null
  timeline?: HandoverEvent[]
}

export interface VerifyResult {
  ok: boolean
  valid: boolean
  message?: string
  verification?: {
    voucher_no: string
    receipt_id: string
    status: string
    source_code: string
    bag_id: string
    bag_label: string | null
    physical_code: string | null
    seal_codes: string[]
    sampling_location: string | null
    sampling_point: string | null
    handover_person: string | null
    receiver_person: string | null
    point_id: string | null
    point_name: string | null
    signatures: HandoverSignature[]
    issued_at: string | null
    signed_at: string | null
    material_no?: string | null
  }
}

export interface HandoverActionResult<T = unknown> {
  ok: boolean
  message: string
  request?: HandoverRequest
  bag?: HandoverBag
  receipt?: HandoverReceipt
  voucher?: HandoverReceipt
}

async function postJson<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  const data = (await response.json()) as T & { detail?: string; message?: string }
  if (!response.ok) {
    throw new Error(data.detail ?? data.message ?? `接口返回 ${response.status}，操作未完成`)
  }
  return data
}

export async function getOverview(): Promise<{ ok: boolean; generated_at: string; state: HandoverState }> {
  const response = await request('/api/core/handover/overview')
  if (!response.ok) throw new Error('交接总览读取失败')
  return (await response.json()) as { ok: boolean; generated_at: string; state: HandoverState }
}

export async function getTimeline(source = 'C902'): Promise<TimelineResult> {
  const response = await request(`/api/core/handover/timeline?source=${encodeURIComponent(source)}`)
  if (!response.ok) throw new Error('交接时间线读取失败')
  return (await response.json()) as TimelineResult
}

export async function getBoard(source = 'C902'): Promise<BoardResult> {
  const response = await request(`/api/core/handover/board?source=${encodeURIComponent(source)}`)
  if (!response.ok) throw new Error('并排看板读取失败')
  return (await response.json()) as BoardResult
}

export async function resolveCode(code: string): Promise<ResolveResult> {
  const response = await request(`/api/core/handover/resolve?code=${encodeURIComponent(code)}`)
  if (!response.ok) {
    const data = (await response.json().catch(() => null)) as { detail?: string } | null
    throw new Error(data?.detail ?? `未找到编码 ${code} 对应的芯样实物`)
  }
  return (await response.json()) as ResolveResult
}

export function verifyCode(code: string): Promise<VerifyResult> {
  return postJson<VerifyResult>('/api/core/handover/verify', { code })
}

export function verifyVoucher(voucherNo: string): Promise<VerifyResult> {
  return postJson<VerifyResult>('/api/core/handover/verify', { voucher_no: voucherNo })
}

export function registerRequest(values: {
  point_id: string
  purpose?: string
  applicant?: string
  contact?: string
  code?: string
  bag_id?: string
  source_code?: string
}): Promise<HandoverActionResult<HandoverRequest>> {
  return postJson<HandoverActionResult<HandoverRequest>>('/api/core/handover/requests', values)
}

export function rerouteBag(values: {
  new_seal_code: string
  code?: string
  bag_id?: string
  new_code?: string
  reason?: string
  basis_no?: string
  target_point_id?: string
  operator?: string
}): Promise<HandoverActionResult<HandoverBag>> {
  return postJson<HandoverActionResult<HandoverBag>>('/api/core/handover/reroute', values)
}

export function dispatchBag(values: {
  point_id: string
  code?: string
  bag_id?: string
  operator?: string
  note?: string
}): Promise<HandoverActionResult<HandoverBag>> {
  return postJson<HandoverActionResult<HandoverBag>>('/api/core/handover/dispatch', values)
}

export function claimBag(values: {
  code?: string
  bag_id?: string
  point_id?: string
  receiver_signer?: string
  handover_signer?: string
  remark?: string
}): Promise<HandoverActionResult<HandoverReceipt>> {
  return postJson<HandoverActionResult<HandoverReceipt>>('/api/core/handover/claim', values)
}

export function resetScenario(): Promise<{ ok: boolean; message: string }> {
  return postJson<{ ok: boolean; message: string }>('/api/core/handover/reset', {})
}
