<template>
  <section class="ho-panel" data-testid="core-handover-panel" data-source="C902">
    <header class="ho-panel-head">
      <div>
        <h3 class="ho-panel-title">芯样交接视图 · 按实物追查 C902</h3>
        <p class="ho-panel-sub">
          原号 <strong>C902</strong> 拆出<strong>甲袋</strong>、<strong>乙袋</strong> 两个物理袋；
          交接时间线记录每袋的去向、责任人与时间，并排看板列出同源而接收点不同的待办与签收记录。
        </p>
      </div>
      <div class="ho-head-actions">
        <button class="btn" data-testid="ho-refresh" type="button" :disabled="loading" @click="loadAll">
          {{ loading ? '加载中…' : '刷新交接视图' }}
        </button>
        <button
          v-if="!confirmReset"
          class="btn ghost"
          data-testid="ho-reset"
          type="button"
          @click="confirmReset = true"
        >
          重置演示场景
        </button>
        <button
          v-else
          class="btn"
          data-testid="ho-reset-confirm"
          type="button"
          @click="doReset"
          @blur="confirmReset = false"
        >
          再次点击确认重置
        </button>
      </div>
    </header>

    <div v-if="notice" class="ho-notice" :class="notice.type === 'error' ? 'ho-notice-error' : 'ho-notice-ok'" data-testid="ho-message" role="status">
      <span>{{ notice.text }}</span>
      <RouterLink v-if="notice.material" class="ho-material-link" to="/material" data-testid="ho-goto-material">
        查看材料取样清单回写 →
      </RouterLink>
      <button class="ho-notice-close" type="button" aria-label="关闭提示" @click="notice = null">×</button>
    </div>

    <div class="ho-facts" data-testid="ho-facts">
      <article class="ho-fact"><span>来源原号</span><strong>C902</strong></article>
      <article class="ho-fact"><span>同源物理袋</span><strong>{{ board?.same_source.physical_bag_count ?? 2 }} 袋</strong></article>
      <article class="ho-fact"><span>已签收（甲袋归甲）</span><strong>{{ board?.same_source.current_receipt_count ?? 1 }} 份凭证</strong></article>
      <article class="ho-fact"><span>同批有效待办</span><strong>{{ board?.same_source.active_request_count ?? 2 }} 项</strong></article>
      <article class="ho-fact" :class="{ 'ho-fact-conflict': board?.same_source.ownership_conflict }">
        <span>乙袋归属</span>
        <strong>{{ board?.same_source.ownership_conflict ? '冲突待领取裁决' : '已唯一交付' }}</strong>
      </article>
    </div>

    <!-- 编码追查：原号 / 物理子样号 / 新旧封签 / 新号 / 凭证号 -->
    <form class="ho-lookup" data-testid="ho-lookup-form" @submit.prevent="doLookup">
      <label class="ho-lookup-field">
        <span>旧编码 / 封签追查实际物理子样</span>
        <input
          v-model="lookupCode"
          data-testid="ho-lookup-input"
          type="text"
          placeholder="C902、C902-B、FS-C902-B-01（旧封签）、C902-Y2（新号）、FS-C902-B-02（新封签）或凭证号"
        />
      </label>
      <button class="btn primary" data-testid="ho-lookup-btn" type="submit" :disabled="acting">追查实物</button>
    </form>

    <div v-if="lookup" class="ho-lookup-result" data-testid="ho-lookup-result">
      <div class="ho-lookup-head">
        <span class="ho-tag ho-tag-source">追查命中：{{ lookup.resolved === 'source' ? '来源原号' : lookup.resolved === 'voucher' ? '接收凭证' : '物理袋' }}</span>
        <span class="ho-lookup--query">查询编码 <code>{{ lookup.query }}</code> → 实际对象
          <strong>{{ lookup.resolved === 'source' ? lookup.source_code : lookup.bag?.physical_code ?? lookup.receipt?.voucher_no }}</strong>
        </span>
      </div>

      <div v-if="lookup.resolved === 'source' && lookup.source" class="ho-source-detail">
        <p class="ho-source-meta">
          {{ lookup.source.name }}｜批次 {{ lookup.source.batch_no }}｜采样位置 {{ lookup.source.sampling_location }}｜采样人 {{ lookup.source.sampler }}
        </p>
        <div class="ho-lookup-bags">
          <article v-for="bag in lookup.bags" :key="bag.bag_id" class="ho-mini-bag" :data-testid="`lookup-bag-${bag.bag_id}`">
            <header>
              <strong>{{ bag.bag_label }}（{{ bag.physical_code }}）</strong>
              <span class="ho-status" :class="statusClass(bag.status)">{{ bag.status }}</span>
            </header>
            <p class="ho-mini-loc">采样位置：{{ bag.sampling_location }}</p>
            <p class="ho-seal-line">
              封签/编码：
              <button
                v-for="alias in bag.aliases"
                :key="alias.code"
                class="ho-seal-chip"
                type="button"
                :data-testid="`lookup-alias-${alias.code}`"
                @click="lookupBy(alias.code)"
              >
                {{ alias.kind }}：{{ alias.code }}
              </button>
            </p>
            <p v-if="bag.current_receipt" class="ho-mini-receipt">
              当前接收凭证 {{ bag.current_receipt.voucher_no }}｜接收人 {{ bag.current_receipt.receiver_signer }}｜{{ bag.current_receipt.signed_at }}
            </p>
            <p v-else class="ho-mini-receipt ho-muted">尚无当前签收凭证</p>
          </article>
        </div>
      </div>

      <div v-else-if="lookup.bag" class="ho-bag-detail" :data-testid="`lookup-bag-${lookup.bag.bag_id}`">
        <div class="ho-bag-title">
          <strong>{{ lookup.bag.bag_label }} · 物理子样 {{ lookup.bag.physical_code }}</strong>
          <span class="ho-status" :class="statusClass(lookup.bag.status)">{{ lookup.bag.status }}</span>
          <span class="ho-muted">来源原号 {{ lookup.bag.source_code }}｜{{ lookup.bag.diameter }}</span>
        </div>
        <p class="ho-bag-loc">核对采样位置：{{ lookup.bag.sampling_location }}；复核结论：{{ lookup.bag.review.conclusion }}（{{ lookup.bag.review.reviewer }}，{{ lookup.bag.review.reviewed_at }}）</p>
        <p class="ho-seal-line">
          同一实物的全部编码别名（新旧封签均指向本袋，没有第二个实物）：
          <button
            v-for="alias in lookup.bag.aliases"
            :key="alias.code"
            class="ho-seal-chip"
            type="button"
            @click="lookupBy(alias.code)"
          >
            {{ alias.kind }}：{{ alias.code }}
          </button>
        </p>
        <div v-if="lookup.current_receipt" class="ho-receipt-box" data-testid="lookup-current-receipt">
          <p><strong>同一次实际交付：</strong>接收凭证 {{ lookup.current_receipt.voucher_no }}｜{{ lookup.current_receipt.receiver_role }}：{{ lookup.current_receipt.receiver_signer }}｜移交人 {{ lookup.current_receipt.handover_signer }}｜签收时间 {{ lookup.current_receipt.signed_at }}</p>
          <button class="link" type="button" @click="verifyReceipt(lookup.current_receipt?.voucher_no ?? '')">核验该凭证（采样位置/移交人/双方签收）</button>
        </div>
        <p v-else class="ho-muted">该物理袋尚未产生当前接收凭证；任何旧编码查询都只返回这一个物理子样。</p>
      </div>

      <div v-else-if="lookup.receipt" class="ho-receipt-box">
        <p><strong>凭证 {{ lookup.receipt.voucher_no }}</strong> 对应 {{ lookup.receipt.bag_id }}，状态 {{ lookup.receipt.status }}。</p>
        <button class="link" type="button" @click="verifyReceipt(lookup.receipt?.voucher_no ?? '')">展开凭证核验</button>
      </div>
    </div>

    <!-- 交接时间线 -->
    <section class="ho-block" data-testid="handover-timeline">
      <h4 class="ho-block-title">
        交接时间线
        <span class="ho-block-hint">按时间列出每袋的去向、责任人和时间；原号 C902 可看到拆出的两袋与交出事件</span>
      </h4>
      <ol v-if="timelineItems.length" class="ho-timeline" data-testid="timeline-list">
        <li
          v-for="event in timelineItems"
          :key="event.event_id"
          class="ho-tl-item"
          :data-testid="`timeline-event-${event.event_id}`"
          :data-kind="event.kind"
        >
          <span class="ho-tl-dot" :class="`ho-dot-${event.kind}`"></span>
          <article class="ho-tl-card">
            <div class="ho-tl-head">
              <span class="ho-tag" :class="`ho-tag-${event.kind}`">{{ event.kind_label }}</span>
              <span class="ho-tl-time">{{ event.time }}</span>
              <span v-if="event.bag_label" class="ho-bag-chip" :data-testid="`timeline-bag-${event.event_id}`">{{ event.bag_label }}</span>
            </div>
            <h5 class="ho-tl-title">{{ event.title }}</h5>
            <dl class="ho-tl-meta">
              <div><dt>去向</dt><dd data-testid="timeline-destination">{{ event.destination }}</dd></div>
              <div><dt>责任人</dt><dd data-testid="timeline-owner">{{ event.owner }}</dd></div>
              <div><dt>移交/操作人</dt><dd>{{ event.actor }}</dd></div>
            </dl>
            <p v-if="event.detail" class="ho-tl-detail">{{ event.detail }}</p>
            <p v-if="event.voucher_no || event.request_id || event.basis_id" class="ho-tl-refs">
              <span v-if="event.voucher_no" class="ho-ref-chip" @click="verifyReceipt(event.voucher_no ?? '')">接收凭证 {{ event.voucher_no }}</span>
              <span v-if="event.request_id" class="ho-ref-chip">待办 {{ event.request_id }}</span>
              <span v-if="event.basis_id" class="ho-ref-chip">转送依据 {{ event.basis_id }}</span>
            </p>
          </article>
        </li>
      </ol>
      <p v-else class="ho-empty">暂无交接事件</p>
    </section>

    <!-- 并排看板 -->
    <section class="ho-block" data-testid="handover-board">
      <h4 class="ho-block-title">
        同源并排看板
        <span class="ho-block-hint">C902 同批来源 · 不同接收点的待办与签收记录并排核对</span>
      </h4>
      <div v-if="board" class="ho-board-grid">
        <article
          v-for="col in board.columns"
          :key="col.point_id"
          class="ho-column"
          :data-testid="`board-column-${col.point_id}`"
          :data-point="col.point_id"
        >
          <header class="ho-col-head">
            <div>
              <h5>{{ col.point_name }}</h5>
              <p class="ho-col-role">{{ col.role }}</p>
            </div>
            <div class="ho-col-badges">
              <span v-if="col.qualified" class="ho-qualified" data-testid="`qualified-${col.point_id}`">合格实验点</span>
              <span class="ho-contact">联系人 {{ col.contact }}</span>
            </div>
          </header>

          <div
            v-for="rec in col.records"
            :key="`${col.point_id}-${rec.bag_id}`"
            class="ho-record"
            :data-testid="`board-record-${col.point_id}-${rec.bag_id}`"
          >
            <div class="ho-record-title">
              <strong>{{ rec.bag_label }} · {{ rec.physical_code }}</strong>
              <span class="ho-status" :class="statusClass(rec.status)">{{ rec.status }}</span>
            </div>
            <p class="ho-record-loc">采样位置：{{ rec.sampling_location }}</p>
            <p class="ho-seal-line">
              <button
                v-for="seal in rec.seals"
                :key="seal.seal_code"
                class="ho-seal-chip"
                type="button"
                :data-testid="`board-seal-${seal.seal_code}`"
                @click="lookupBy(seal.seal_code)"
              >
                {{ seal.label }} {{ seal.seal_code }}<template v-if="seal.new_code">（新号 {{ seal.new_code }}）</template>
              </button>
            </p>
            <div v-if="rec.current_receipt" class="ho-receipt-box ho-receipt-compact" data-testid="board-current-receipt">
              <p>
                接收凭证 <strong>{{ rec.current_receipt.voucher_no }}</strong><br />
                签收人 {{ rec.current_receipt.receiver_signer }}｜移交人 {{ rec.current_receipt.handover_signer }}｜{{ rec.current_receipt.signed_at }}
              </p>
              <button class="link" type="button" :data-testid="`verify-btn-${rec.bag_id}`" @click="verifyReceipt(rec.current_receipt?.voucher_no ?? '')">
                核验凭证（采样位置/双方签收）
              </button>
            </div>
            <div v-else class="ho-record-actions">
              <button
                class="btn primary small"
                type="button"
                :data-testid="`claim-btn-${col.point_id}-${rec.bag_id}`"
                :disabled="acting"
                @click="claimFromColumn(col, rec)"
              >
                领取签收·发接收凭证
              </button>
              <button
                class="btn small"
                type="button"
                :data-testid="`dispatch-btn-${col.point_id}-${rec.bag_id}`"
                :disabled="acting"
                @click="dispatchFromColumn(col, rec)"
              >
                仓库分送到此点
              </button>
            </div>
          </div>

          <div
            v-for="todo in col.todos"
            :key="todo.request_id"
            class="ho-todo"
            :data-testid="`board-todo-${todo.request_id}`"
          >
            <div class="ho-todo-head">
              <span class="ho-todo-id">待办 {{ todo.request_id }}</span>
              <span class="ho-todo-status" :class="todo.status === '已登记' ? 'ho-todo-pending' : 'ho-todo-done'">{{ todo.status }}</span>
            </div>
            <p class="ho-todo-purpose">{{ todo.purpose }}</p>
            <p class="ho-todo-meta">申请人 {{ todo.applicant }}｜登记 {{ todo.registered_at }}<span v-if="todo.initial">｜初始申请保留</span></p>
            <div class="ho-todo-actions">
              <button class="link" type="button" :data-testid="`todo-check-${todo.request_id}`" @click="toggleTodo(todo.request_id)">
                {{ expandedTodo === todo.request_id ? '收起核对' : '核对待办 / 转送依据' }}
              </button>
              <button
                class="link ho-claim-link"
                type="button"
                :data-testid="`todo-claim-${todo.request_id}`"
                :disabled="acting"
                @click="claimTodo(col, todo)"
              >
                此点并发领取（只准一份凭证）
              </button>
            </div>
            <div v-if="expandedTodo === todo.request_id" class="ho-todo-detail" data-testid="todo-detail">
              <p><strong>初始申请：</strong>{{ todo.purpose }}（{{ todo.registered_at }} 登记，当前状态「{{ todo.status }}」）</p>
              <template v-if="col.basis.length">
                <p v-for="b in col.basis" :key="b.basis_id" class="ho-basis-card" :data-testid="`basis-${b.basis_id}`">
                  <strong>转送依据 {{ b.basis_id }}（{{ b.document }}）</strong><br />
                  {{ b.from_point_name }} → {{ b.to_point_name }}｜{{ b.operator }}｜{{ b.created_at }}<br />
                  {{ b.reason }}
                </p>
              </template>
              <p v-else class="ho-muted">本点暂未关联转送依据。</p>
            </div>
            <div v-else-if="col.basis.length" class="ho-basis-inline" :data-testid="`basis-inline-${todo.request_id}`">
              转送依据：{{ col.basis[0].basis_id }}（{{ col.basis[0].from_point_name }} → {{ col.basis[0].to_point_name }}）
            </div>
          </div>

          <div v-if="!col.records.length && !col.todos.length" class="ho-empty-col">暂无同源记录</div>
        </article>
      </div>
      <p class="ho-board-note" data-testid="board-rule-note">
        规则：同一份 C902 乙袋只安排交到一个实验点；同一物理袋重复领取由后端并发事务拦截，只发一份当前接收凭证；
        未中选收件点的初始申请与转送依据始终保留可查。
      </p>
    </section>

    <!-- 业务操作区 -->
    <section class="ho-block ho-ops" data-testid="handover-ops">
      <div class="ho-op-card">
        <h4>登记同批分送请求</h4>
        <form class="ho-op-form" @submit.prevent="submitRequest">
          <label>
            <span>接收实验点</span>
            <select v-model="regForm.point_id" data-testid="reg-point">
              <option v-for="p in pointOptions" :key="p.point_id" :value="p.point_id">{{ p.point_name }}（{{ p.contact }}）</option>
            </select>
          </label>
          <label>
            <span>申请人</span>
            <input v-model="regForm.applicant" data-testid="reg-applicant" placeholder="如：许衡" />
          </label>
          <label class="ho-op-wide">
            <span>申请用途</span>
            <input v-model="regForm.purpose" data-testid="reg-purpose" placeholder="如：与甲袋做对照试验" />
          </label>
          <button class="btn primary" type="submit" data-testid="reg-submit" :disabled="acting">登记请求并生成待办</button>
        </form>
      </div>

      <div class="ho-op-card">
        <h4>改签 / 补贴封签（新旧码同一实物）</h4>
        <form class="ho-op-form" @submit.prevent="submitReroute">
          <label>
            <span>追查对象（袋/旧码）</span>
            <input v-model="rerouteForm.code" data-testid="reroute-code" placeholder="C902-B 或 FS-C902-B-01" />
          </label>
          <label>
            <span>新封签号</span>
            <input v-model="rerouteForm.new_seal_code" data-testid="reroute-seal" placeholder="如：FS-C902-B-03" />
          </label>
          <label>
            <span>新号（可选）</span>
            <input v-model="rerouteForm.new_code" data-testid="reroute-newcode" placeholder="如：C902-Y3" />
          </label>
          <label>
            <span>改送目标点</span>
            <select v-model="rerouteForm.target_point_id" data-testid="reroute-target">
              <option v-for="p in pointOptions" :key="p.point_id" :value="p.point_id">{{ p.point_name }}</option>
            </select>
          </label>
          <label class="ho-op-wide">
            <span>改签/转送依据说明</span>
            <input v-model="rerouteForm.reason" data-testid="reroute-reason" placeholder="如：补充封签并按对照安排改送" />
          </label>
          <button class="btn primary" type="submit" data-testid="reroute-submit" :disabled="acting">办理改签补贴封签</button>
        </form>
      </div>

      <div class="ho-op-card">
        <h4>实验室凭芯样收样凭证核验</h4>
        <form class="ho-op-form" @submit.prevent="doVerify">
          <label class="ho-op-wide">
            <span>接收凭证号 / 封签 / 原号</span>
            <input v-model="verifyInput" data-testid="verify-input" placeholder="如：XSPZ-C902-A-20261203-01、FS-C902-B-02" />
          </label>
          <button class="btn primary" type="submit" data-testid="verify-submit" :disabled="acting">核对采样位置、移交人和双方签收</button>
        </form>
        <div v-if="verifyResult" class="ho-verify" data-testid="verify-result">
          <template v-if="verifyResult.verification">
            <p class="ho-verify-valid" :class="verifyResult.valid ? 'ho-ok-text' : 'ho-error-text'">
              {{ verifyResult.valid ? '✓ 凭证有效，定位到实际接收袋' : '✗ ' + (verifyResult.message || '凭证状态异常') }}
            </p>
            <dl class="ho-verify-dl">
              <div><dt>接收凭证</dt><dd>{{ verifyResult.verification.voucher_no }}</dd></div>
              <div><dt>实际接收袋</dt><dd>{{ verifyResult.verification.bag_label }}（{{ verifyResult.verification.physical_code }}）</dd></div>
              <div><dt>封签编码</dt><dd>{{ verifyResult.verification.seal_codes.join('、') }}</dd></div>
              <div><dt>采样位置</dt><dd>{{ verifyResult.verification.sampling_location }}（采样点 {{ verifyResult.verification.sampling_point }}）</dd></div>
              <div><dt>接收实验点</dt><dd>{{ verifyResult.verification.point_name }}</dd></div>
              <div><dt>移交人</dt><dd>{{ verifyResult.verification.handover_person }}</dd></div>
              <div><dt>接收人</dt><dd>{{ verifyResult.verification.receiver_person }}（{{ verifyResult.verification.signed_at }}）</dd></div>
              <div><dt>双方签收</dt><dd>
                <span v-for="sig in verifyResult.verification.signatures" :key="sig.role" class="ho-sig">
                  {{ sig.role }}：{{ sig.name }}（{{ sig.signed_at }}）
                </span>
              </dd></div>
              <div v-if="verifyResult.verification.material_no"><dt>材料清单回写</dt><dd>{{ verifyResult.verification.material_no }}</dd></div>
            </dl>
          </template>
          <p v-else class="ho-error-text">{{ verifyResult.message }}</p>
        </div>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import {
  claimBag,
  dispatchBag,
  getBoard,
  getTimeline,
  registerRequest,
  rerouteBag,
  resetScenario,
  resolveCode,
  verifyCode,
  type BoardColumn,
  type BoardResult,
  type HandoverBag,
  type HandoverEvent,
  type HandoverRequest,
  type ResolveResult,
  type TimelineResult,
  type VerifyResult,
} from '@/api/core-handover'

interface Notice {
  type: 'ok' | 'error'
  text: string
  material?: boolean
}

const board = ref<BoardResult | null>(null)
const timeline = ref<TimelineResult | null>(null)
const lookup = ref<ResolveResult | null>(null)
const verifyResult = ref<VerifyResult | null>(null)
const notice = ref<Notice | null>(null)
const loading = ref(false)
const acting = ref(false)
const confirmReset = ref(false)
const expandedTodo = ref<string | null>(null)

const lookupCode = ref('C902')
const verifyInput = ref('XSPZ-C902-A-20261203-01')

const regForm = reactive({ point_id: 'LAB-COMP', applicant: '', purpose: '' })
const rerouteForm = reactive({
  code: 'C902-B',
  new_seal_code: '',
  new_code: '',
  target_point_id: 'LAB-COMP',
  reason: '',
})

const timelineItems = computed<HandoverEvent[]>(() => timeline.value?.items ?? [])
const pointOptions = computed<BoardColumn[]>(() => board.value?.columns ?? [])

function statusClass(status: string): string {
  if (status === '已签收') return 'ho-status-signed'
  if (status === '已分送待领取') return 'ho-status-dispatched'
  if (status === '待分送') return 'ho-status-pending'
  if (status === '已复核') return 'ho-status-reviewed'
  return 'ho-status-other'
}

function showNotice(type: Notice['type'], text: string, material = false): void {
  notice.value = { type, text, material }
}

async function loadAll(): Promise<void> {
  loading.value = true
  try {
    const [boardResult, timelineResult] = await Promise.all([getBoard('C902'), getTimeline('C902')])
    board.value = boardResult
    timeline.value = timelineResult
  } catch (error) {
    showNotice('error', error instanceof Error ? error.message : '交接视图加载失败')
  } finally {
    loading.value = false
  }
}

async function doLookup(): Promise<void> {
  const code = lookupCode.value.trim()
  if (!code) {
    showNotice('error', '请输入要追查的原号、封签或凭证编码')
    return
  }
  acting.value = true
  try {
    lookup.value = await resolveCode(code)
    notice.value = null
  } catch (error) {
    lookup.value = null
    showNotice('error', error instanceof Error ? error.message : '编码追查失败')
  } finally {
    acting.value = false
  }
}

function lookupBy(code: string): void {
  lookupCode.value = code
  void doLookup()
}

function toggleTodo(requestId: string): void {
  expandedTodo.value = expandedTodo.value === requestId ? null : requestId
}

async function runAction(
  action: () => Promise<{ ok: boolean; message: string }>,
  successPrefix: string,
): Promise<boolean> {
  acting.value = true
  try {
    const result = await action()
    if (!result.ok) {
      showNotice('error', result.message)
      return false
    }
    showNotice('ok', `${successPrefix}：${result.message}`, result.message.includes('材料取样清单'))
    await loadAll()
    return true
  } catch (error) {
    showNotice('error', error instanceof Error ? error.message : '交接操作失败')
    return false
  } finally {
    acting.value = false
  }
}

function claimFromColumn(col: BoardColumn, rec: HandoverBag): void {
  void runAction(
    () => claimBag({ bag_id: rec.bag_id, point_id: col.point_id, receiver_signer: col.contact }),
    '领取签收成功',
  )
}

function claimTodo(col: BoardColumn, todo: HandoverRequest): void {
  void runAction(
    () => claimBag({ bag_id: todo.bag_id, point_id: col.point_id, receiver_signer: col.contact }),
    '领取签收成功',
  )
}

function dispatchFromColumn(col: BoardColumn, rec: HandoverBag): void {
  void runAction(
    () => dispatchBag({ bag_id: rec.bag_id, point_id: col.point_id, note: `由${col.short_name}看板办理分送` }),
    '仓库分送完成',
  )
}

async function submitRequest(): Promise<void> {
  if (!regForm.point_id) {
    showNotice('error', '请选择接收实验点')
    return
  }
  await runAction(
    () =>
      registerRequest({
        point_id: regForm.point_id,
        applicant: regForm.applicant,
        purpose: regForm.purpose,
        bag_id: 'BAG-C902-B',
        source_code: 'C902',
      }),
    '请求已登记',
  )
}

async function submitReroute(): Promise<void> {
  if (!rerouteForm.new_seal_code.trim()) {
    showNotice('error', '请填写补贴新封签号')
    return
  }
  await runAction(
    () =>
      rerouteBag({
        code: rerouteForm.code || 'C902-B',
        new_seal_code: rerouteForm.new_seal_code,
        new_code: rerouteForm.new_code || undefined,
        target_point_id: rerouteForm.target_point_id || undefined,
        reason: rerouteForm.reason,
      }),
    '改签完成',
  )
}

async function doVerify(): Promise<void> {
  const code = verifyInput.value.trim()
  if (!code) {
    showNotice('error', '请输入凭证号、封签或原号进行核验')
    return
  }
  acting.value = true
  try {
    // 凭证号与编码统一走 verify(code)，后端可识别凭证号
    verifyResult.value = await verifyCode(code)
    if (!verifyResult.value.valid && verifyResult.value.message) {
      showNotice('error', verifyResult.value.message)
    }
  } catch (error) {
    verifyResult.value = null
    showNotice('error', error instanceof Error ? error.message : '凭证核验失败')
  } finally {
    acting.value = false
  }
}

function verifyReceipt(voucherNo: string): void {
  if (!voucherNo) return
  verifyInput.value = voucherNo
  void doVerify()
  document.querySelector('[data-testid="handover-ops"]')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

async function doReset(): Promise<void> {
  acting.value = true
  try {
    const result = await resetScenario()
    confirmReset.value = false
    lookup.value = null
    verifyResult.value = null
    expandedTodo.value = null
    showNotice('ok', result.message)
    await loadAll()
  } catch (error) {
    showNotice('error', error instanceof Error ? error.message : '重置失败')
  } finally {
    acting.value = false
  }
}

onMounted(loadAll)
</script>

<style scoped>
.ho-panel {
  margin: 18px 0 26px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.ho-panel-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  flex-wrap: wrap;
}
.ho-panel-title {
  margin: 0;
  font-size: 20px;
  letter-spacing: -0.01em;
  color: #173c32;
}
.ho-panel-sub {
  margin: 6px 0 0;
  font-size: 13px;
  line-height: 1.7;
  color: var(--muted, #50665e);
  max-width: 900px;
}
.ho-head-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.ho-notice {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.6;
  border: 1px solid;
}
.ho-notice-ok {
  background: #e9f5ec;
  border-color: #b7dfc2;
  color: #1e6b3a;
}
.ho-notice-error {
  background: #fdeceb;
  border-color: #f3c2bd;
  color: #b42318;
}
.ho-material-link {
  color: inherit;
  font-weight: 700;
  text-decoration: underline;
  white-space: nowrap;
}
.ho-notice-close {
  margin-left: auto;
  border: none;
  background: transparent;
  font-size: 18px;
  line-height: 1;
  cursor: pointer;
  color: inherit;
}
.ho-facts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 10px;
}
.ho-fact {
  background: #fff;
  border: 1px solid var(--border, #cfdbd5);
  border-top: 3px solid #708c70;
  border-radius: 10px;
  padding: 10px 14px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.ho-fact span {
  font-size: 12px;
  color: var(--muted, #50665e);
}
.ho-fact strong {
  font-size: 17px;
  color: #192e27;
}
.ho-fact-conflict {
  border-top-color: #c2703d;
  background: #fdf6ef;
}
.ho-fact-conflict strong {
  color: #a34e1d;
}
.ho-lookup {
  display: flex;
  gap: 10px;
  align-items: flex-end;
  background: #fff;
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 10px;
  padding: 14px;
}
.ho-lookup-field {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-size: 12px;
  color: var(--muted, #50665e);
}
.ho-lookup-field input {
  font: inherit;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 9px 10px;
}
.ho-lookup-result {
  background: #fff;
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 10px;
  padding: 14px;
}
.ho-lookup-head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 10px;
  font-size: 13px;
}
.ho-lookup-query code {
  background: #e6ede7;
  padding: 2px 6px;
  border-radius: 4px;
  font-family: 'IBM Plex Mono', monospace;
}
.ho-source-meta,
.ho-bag-loc {
  font-size: 13px;
  color: #344e40;
  line-height: 1.7;
  margin: 6px 0;
}
.ho-lookup-bags {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 10px;
}
.ho-mini-bag,
.ho-bag-detail {
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 8px;
  padding: 12px;
  background: #fbfcfb;
}
.ho-mini-bag header,
.ho-bag-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 14px;
}
.ho-mini-loc,
.ho-mini-receipt {
  font-size: 12.5px;
  line-height: 1.7;
  margin: 6px 0 0;
  color: #344e40;
}
.ho-seal-line {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  font-size: 12.5px;
  color: var(--muted, #50665e);
  margin: 8px 0 0;
}
.ho-seal-chip {
  border: 1px solid #b9cdc2;
  background: #eef4f0;
  color: #173c32;
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 12px;
  cursor: pointer;
  line-height: 1.5;
}
.ho-seal-chip:hover {
  background: #dce9cc;
  border-color: #708c70;
}
.ho-muted {
  color: var(--muted, #50665e);
}
.ho-receipt-box {
  margin-top: 10px;
  border: 1px dashed #708c70;
  background: #f2f7f3;
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.7;
}
.ho-receipt-compact {
  margin: 8px 0 0;
}
.ho-block {
  background: transparent;
}
.ho-block-title {
  margin: 0 0 12px;
  font-size: 17px;
  color: #173c32;
  display: flex;
  align-items: baseline;
  gap: 10px;
  flex-wrap: wrap;
}
.ho-block-hint {
  font-size: 12.5px;
  font-weight: 400;
  color: var(--muted, #50665e);
}
.ho-timeline {
  list-style: none;
  margin: 0;
  padding: 6px 0 6px 30px;
  position: relative;
}
.ho-timeline::before {
  content: '';
  position: absolute;
  left: 8px;
  top: 10px;
  bottom: 10px;
  width: 2px;
  background: var(--border, #cfdbd5);
}
.ho-tl-item {
  position: relative;
  margin-bottom: 12px;
}
.ho-tl-dot {
  position: absolute;
  left: -28px;
  top: 16px;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: #fff;
  border: 3px solid #708c70;
}
.ho-dot-claim { border-color: #1e7a46; background: #1e7a46; }
.ho-dot-reroute { border-color: #b06a1f; background: #b06a1f; }
.ho-dot-handover_out, .ho-dot-dispatch { border-color: #1f6feb; background: #1f6feb; }
.ho-dot-review { border-color: #7a5af8; background: #7a5af8; }
.ho-dot-split, .ho-dot-pack, .ho-dot-sample { border-color: #0e7c86; background: #0e7c86; }
.ho-dot-request, .ho-dot-dispatch_todo { border-color: #c2703d; background: #c2703d; }
.ho-tl-card {
  background: #fff;
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 10px;
  padding: 10px 14px;
}
.ho-tl-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.ho-tl-time {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 12px;
  color: var(--muted, #50665e);
}
.ho-bag-chip {
  font-size: 12px;
  font-weight: 700;
  color: #173c32;
  background: #dce9cc;
  border-radius: 6px;
  padding: 2px 8px;
}
.ho-tag {
  display: inline-block;
  font-size: 11.5px;
  border-radius: 4px;
  padding: 2px 8px;
  background: #e6ede7;
  color: #344e40;
  white-space: nowrap;
}
.ho-tag-claim { background: #e6f4ea; color: #1e7a46; }
.ho-tag-reroute { background: #fdf0e2; color: #a34e1d; }
.ho-tag-handover_out, .ho-tag-dispatch { background: #e8f0fe; color: #1a56c4; }
.ho-tag-review { background: #efeafe; color: #5b3fd4; }
.ho-tag-split, .ho-tag-pack, .ho-tag-sample { background: #e0f4f5; color: #0b646c; }
.ho-tag-request, .ho-tag-dispatch_todo { background: #fbeadd; color: #9a4d18; }
.ho-tag-source { background: #173c32; color: #fff; }
.ho-tl-title {
  margin: 7px 0 6px;
  font-size: 14px;
  color: #192e27;
}
.ho-tl-meta {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 4px 18px;
  margin: 0;
}
.ho-tl-meta div {
  display: flex;
  gap: 6px;
  font-size: 12.5px;
  line-height: 1.6;
}
.ho-tl-meta dt {
  color: var(--muted, #50665e);
  flex-shrink: 0;
}
.ho-tl-meta dd {
  margin: 0;
  color: #192e27;
  font-weight: 600;
}
.ho-tl-detail {
  margin: 8px 0 0;
  font-size: 12.5px;
  line-height: 1.7;
  color: #41564c;
}
.ho-tl-refs {
  margin: 8px 0 0;
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
.ho-ref-chip {
  font-size: 11.5px;
  background: #f2f5f0;
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 999px;
  padding: 2px 10px;
  cursor: pointer;
  color: #344e40;
}
.ho-board-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(340px, 1fr));
  gap: 14px;
  align-items: start;
}
.ho-column {
  background: #fff;
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 12px;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.ho-col-head {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  align-items: flex-start;
  border-bottom: 1px solid var(--border, #cfdbd5);
  padding-bottom: 10px;
}
.ho-col-head h5 {
  margin: 0;
  font-size: 15.5px;
  color: #173c32;
}
.ho-col-role {
  margin: 4px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--muted, #50665e);
}
.ho-col-badges {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
  flex-shrink: 0;
}
.ho-qualified {
  font-size: 11.5px;
  background: #e6f4ea;
  color: #1e7a46;
  border-radius: 999px;
  padding: 2px 10px;
  font-weight: 700;
}
.ho-contact {
  font-size: 11.5px;
  color: var(--muted, #50665e);
}
.ho-record {
  border: 1px solid #e2e9e4;
  border-radius: 8px;
  padding: 10px 12px;
  background: #fbfcfb;
}
.ho-record-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  font-size: 13.5px;
  flex-wrap: wrap;
}
.ho-record-loc,
.ho-todo-purpose {
  margin: 6px 0 0;
  font-size: 12.5px;
  line-height: 1.7;
  color: #41564c;
}
.ho-status {
  font-size: 11.5px;
  border-radius: 999px;
  padding: 2px 10px;
  white-space: nowrap;
  background: #eef2ef;
  color: #50665e;
  font-weight: 700;
}
.ho-status-signed { background: #e6f4ea; color: #1e7a46; }
.ho-status-dispatched { background: #e8f0fe; color: #1a56c4; }
.ho-status-pending { background: #fbeadd; color: #9a4d18; }
.ho-status-reviewed { background: #efeafe; color: #5b3fd4; }
.ho-record-actions,
.ho-todo-actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  align-items: center;
  margin-top: 8px;
}
.btn.small {
  min-height: 32px;
  padding: 4px 10px;
  font-size: 12.5px;
}
.ho-todo {
  border: 1px solid #e2e9e4;
  border-left: 4px solid #c2703d;
  border-radius: 8px;
  padding: 10px 12px;
  background: #fffdfb;
}
.ho-todo-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}
.ho-todo-id {
  font-family: 'IBM Plex Mono', monospace;
  font-size: 12px;
  font-weight: 700;
  color: #7a3d12;
}
.ho-todo-status {
  font-size: 11.5px;
  border-radius: 999px;
  padding: 2px 10px;
  font-weight: 700;
}
.ho-todo-pending { background: #fbeadd; color: #9a4d18; }
.ho-todo-done { background: #e6f4ea; color: #1e7a46; }
.ho-todo-meta {
  margin: 5px 0 0;
  font-size: 12px;
  color: var(--muted, #50665e);
}
.ho-claim-link {
  font-weight: 700;
}
.ho-todo-detail {
  margin-top: 8px;
  border-top: 1px dashed var(--border, #cfdbd5);
  padding-top: 8px;
  font-size: 12.5px;
  line-height: 1.7;
}
.ho-basis-card {
  display: block;
  margin-top: 6px;
  background: #f2f7f3;
  border: 1px solid #b7dfc2;
  border-radius: 8px;
  padding: 8px 10px;
  color: #234034;
}
.ho-basis-inline {
  margin-top: 6px;
  font-size: 12px;
  color: #1e6b3a;
  background: #e9f5ec;
  border-radius: 6px;
  padding: 5px 9px;
}
.ho-empty-col,
.ho-empty {
  color: var(--muted, #50665e);
  font-size: 13px;
  text-align: center;
  padding: 18px 0;
}
.ho-board-note {
  margin: 2px 0 0;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--muted, #50665e);
  background: #fff;
  border: 1px dashed var(--border, #cfdbd5);
  border-radius: 8px;
  padding: 10px 14px;
}
.ho-ops {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 14px;
  align-items: start;
}
.ho-op-card {
  background: #fff;
  border: 1px solid var(--border, #cfdbd5);
  border-radius: 12px;
  padding: 14px;
}
.ho-op-card h4 {
  margin: 0 0 10px;
  font-size: 15px;
  color: #173c32;
}
.ho-op-form {
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.ho-op-form label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--muted, #50665e);
}
.ho-op-form input,
.ho-op-form select {
  font: inherit;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px 10px;
  background: #fff;
}
.ho-op-wide {
  width: 100%;
}
.ho-verify {
  margin-top: 12px;
  border-top: 1px solid var(--border, #cfdbd5);
  padding-top: 10px;
}
.ho-verify-valid {
  margin: 0 0 8px;
  font-size: 13.5px;
  font-weight: 700;
}
.ho-ok-text { color: #1e7a46; }
.ho-error-text { color: #b42318; }
.ho-verify-dl {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 6px 16px;
  margin: 0;
}
.ho-verify-dl > div {
  display: flex;
  gap: 6px;
  font-size: 12.5px;
  line-height: 1.6;
}
.ho-verify-dl dt {
  color: var(--muted, #50665e);
  flex-shrink: 0;
}
.ho-verify-dl dd {
  margin: 0;
  font-weight: 600;
  color: #192e27;
}
.ho-sig {
  display: inline-block;
  margin-right: 10px;
  font-weight: 400;
}
@media (max-width: 720px) {
  .ho-lookup {
    flex-direction: column;
    align-items: stretch;
  }
  .ho-tl-meta {
    grid-template-columns: 1fr;
  }
}
</style>
