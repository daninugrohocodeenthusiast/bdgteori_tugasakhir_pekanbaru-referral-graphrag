<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import DOMPurify from 'dompurify'
import { marked } from 'marked'
import {
  Activity,
  ArrowDownRight,
  ArrowRight,
  Bot,
  Check,
  ChevronDown,
  CircleAlert,
  Copy,
  Database,
  Hospital,
  LoaderCircle,
  MapPin,
  Network,
  Send,
  Stethoscope,
  Timer,
  Waypoints,
} from '@lucide/vue'
import { getHealth, getOverview, postChat } from './services/api'

const quickPrompts = [
  {
    label: 'Rujukan Stroke',
    detail: 'Rute BPJS dan CT-Scan aktif',
    icon: Stethoscope,
    question: 'Pasien peserta BPJS di Puskesmas Tambang (Kampar) mengalami gejala Stroke Iskemik Akut (I63.9) dan membutuhkan dokter spesialis saraf serta fasilitas CT-Scan yang aktif. Melalui jalur rujukan berjenjang yang sah, rumah sakit mana saja yang paling direkomendasikan beserta estimasi waktu tempuhnya, dan apakah ada kendala operasional di rumah sakit terdekat?',
  },
  {
    label: 'Bottleneck RS',
    detail: 'Centrality dan catatan kapasitas',
    icon: Activity,
    question: 'Berdasarkan analisis topologi jaringan rujukan dan volume pasien bulanan, rumah sakit mana yang menjadi titik pusat limpahan rujukan (bottleneck) paling kritis di wilayah Pekanbaru dan sekitarnya, serta masalah kapasitas atau fasilitas apa yang sedang terjadi di sana?',
  },
  {
    label: 'Klaster & Darurat',
    detail: 'Louvain dan rute Cath Lab',
    icon: Network,
    question: 'Bagaimana pengelompokan klaster koridor rujukan wilayah yang terbentuk di sekitar Pekanbaru, dan jika terjadi kasus gawat darurat serangan jantung (I21.9) di Puskesmas Bandar Sei Kijang (Pelalawan), rute rujukan tercepat mana yang harus ditempuh menuju rumah sakit dengan fasilitas Cath Lab aktif?',
  },
]

const health = ref({ status: 'checking', database: 'bdgteori', total_nodes: 0, total_relationships: 0 })
const overview = ref({ total_faskes: 0, mitra_bpjs_count: 0, top_bottleneck: 'Belum tersedia', total_clusters: 0 })
const messages = ref([])
const draft = ref('')
const isLoading = ref(false)
const chatLog = ref(null)
const inspector = ref(null)
const copied = ref(false)

const databaseLabel = computed(() => health.value.status === 'ok' ? 'Terhubung' : health.value.status === 'checking' ? 'Menghubungkan' : 'Tidak terhubung')
const resultGraph = computed(() => inspector.value?.graph_data)
const routeRows = computed(() => {
  if (Array.isArray(resultGraph.value)) return resultGraph.value
  if (Array.isArray(resultGraph.value?.rute_darurat)) return resultGraph.value.rute_darurat
  return []
})
const clusterRows = computed(() => resultGraph.value?.klaster || [])
const bottleneckRows = computed(() => Array.isArray(resultGraph.value) && inspector.value?.intent === 'BOTTLENECK_GDS' ? resultGraph.value : [])

function renderMarkdown(content) {
  return DOMPurify.sanitize(marked.parse(content || '', { breaks: true }))
}

function formatIntent(intent) {
  return (intent || 'GRAPH QUERY').replaceAll('_', ' ')
}

function formatMinutes(value) {
  if (value === null || value === undefined) return 'Waktu tidak tersedia'
  return `${Math.round(Number(value))} menit`
}

async function refreshDashboard() {
  try {
    health.value = await getHealth()
  } catch {
    health.value = { ...health.value, status: 'error' }
  }
  try {
    overview.value = await getOverview()
  } catch {
    overview.value = { ...overview.value, total_faskes: 0 }
  }
}

async function scrollChatToEnd() {
  await nextTick()
  if (chatLog.value) chatLog.value.scrollTop = chatLog.value.scrollHeight
}

async function sendQuestion(question = draft.value) {
  const trimmed = question.trim()
  if (!trimmed || isLoading.value) return

  messages.value.push({ role: 'user', content: trimmed })
  draft.value = ''
  isLoading.value = true
  await scrollChatToEnd()

  try {
    const result = await postChat(trimmed)
    inspector.value = result
    messages.value.push({ role: 'assistant', content: result.answer, intent: result.intent })
  } catch (error) {
    messages.value.push({ role: 'error', content: error.message })
  } finally {
    isLoading.value = false
    await scrollChatToEnd()
  }
}

async function copyCypher() {
  if (!inspector.value?.cypher_used) return
  try {
    await navigator.clipboard.writeText(inspector.value.cypher_used)
    copied.value = true
    window.setTimeout(() => { copied.value = false }, 1600)
  } catch {
    copied.value = false
  }
}

onMounted(refreshDashboard)
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <a class="brand" href="#" aria-label="Sistem Rujukan Pekanbaru">
        <span class="brand-mark"><Waypoints :size="21" :stroke-width="1.8" /></span>
        <span class="brand-copy">
          <strong>Rujukan Pekanbaru</strong>
          <small>Jaringan layanan regional</small>
        </span>
      </a>

      <div class="topbar-right">
        <div class="connection-pill" :class="`connection-${health.status}`">
          <span class="status-dot"></span>
          <Database :size="14" />
          <span>{{ databaseLabel }}</span>
          <b>{{ health.database }}</b>
        </div>
        <div class="header-divider"></div>
        <div class="header-stat">
          <span>Faskes</span>
          <strong>{{ overview.total_faskes }}</strong>
        </div>
        <div class="header-stat">
          <span>Mitra BPJS</span>
          <strong>{{ overview.mitra_bpjs_count }}</strong>
        </div>
        <div class="header-stat cluster-stat">
          <span>Klaster</span>
          <strong>{{ overview.total_clusters }}</strong>
        </div>
      </div>
    </header>

    <main class="workspace">
      <section class="conversation-panel" aria-label="Percakapan GraphRAG">
        <div class="conversation-heading">
          <div>
            <div class="eyebrow"><span class="eyebrow-line"></span> ASISTEN RUJUKAN</div>
            <h1>Analisis jaringan rujukan</h1>
          </div>
          <div class="network-summary">
            <span class="summary-icon"><Network :size="17" /></span>
            <span><strong>{{ health.total_nodes }}</strong> nodes <i></i> <strong>{{ health.total_relationships }}</strong> relasi</span>
          </div>
        </div>

        <div class="prompt-section">
          <div class="section-label"><span>Pertanyaan uji</span><span class="label-rule"></span></div>
          <div class="prompt-grid">
            <button
              v-for="(prompt, index) in quickPrompts"
              :key="prompt.label"
              class="prompt-button"
              :disabled="isLoading"
              @click="sendQuestion(prompt.question)"
            >
              <span class="prompt-icon"><component :is="prompt.icon" :size="17" /></span>
              <span class="prompt-content">
                <strong>{{ prompt.label }}</strong>
                <small>{{ prompt.detail }}</small>
              </span>
              <span class="prompt-index">0{{ index + 1 }}</span>
              <ArrowRight class="prompt-arrow" :size="15" />
            </button>
          </div>
        </div>

        <div ref="chatLog" class="chat-log" aria-live="polite">
          <div v-if="messages.length === 0" class="empty-state">
            <div class="empty-art" aria-hidden="true">
              <span class="orbit orbit-one"></span>
              <span class="orbit orbit-two"></span>
              <span class="empty-cross"><Hospital :size="28" :stroke-width="1.5" /></span>
              <span class="orbit-node node-a"></span>
              <span class="orbit-node node-b"></span>
              <span class="orbit-node node-c"></span>
            </div>
            <h2>Mulai dari kebutuhan pasien</h2>
            <p>Ajukan pertanyaan atau pilih skenario untuk menelusuri data jaringan.</p>
            <div class="empty-data-line"><span class="live-indicator"></span> Graf <b>bdgteori</b><span class="empty-separator">/</span> Pekanbaru dan wilayah sekitar</div>
          </div>

          <article
            v-for="(message, index) in messages"
            :key="`${message.role}-${index}`"
            class="message-row"
            :class="`message-${message.role}`"
          >
            <div v-if="message.role !== 'user'" class="message-avatar" :class="{ 'avatar-error': message.role === 'error' }">
              <CircleAlert v-if="message.role === 'error'" :size="16" />
              <Bot v-else :size="17" />
            </div>
            <div class="message-body">
              <div class="message-meta">
                <strong>{{ message.role === 'user' ? 'Anda' : message.role === 'error' ? 'Koneksi terhenti' : 'Asisten GraphRAG' }}</strong>
                <span v-if="message.intent" class="intent-tag">{{ formatIntent(message.intent) }}</span>
              </div>
              <div v-if="message.role === 'user'" class="message-text user-text">{{ message.content }}</div>
              <div v-else-if="message.role === 'error'" class="message-text error-text">{{ message.content }}</div>
              <div v-else class="message-text markdown-body" v-html="renderMarkdown(message.content)"></div>
            </div>
          </article>

          <div v-if="isLoading" class="message-row message-assistant loading-row">
            <div class="message-avatar"><LoaderCircle :size="17" class="spin" /></div>
            <div class="message-body">
              <div class="message-meta"><strong>Menelusuri jaringan</strong><span class="loading-stage">Neo4j <i></i> Gemini</span></div>
              <div class="loading-track"><span></span></div>
            </div>
          </div>
        </div>

        <form class="composer" @submit.prevent="sendQuestion()">
          <label class="sr-only" for="question-input">Pertanyaan tentang jaringan rujukan</label>
          <textarea
            id="question-input"
            v-model="draft"
            rows="1"
            placeholder="Tanyakan rute rujukan, kapasitas, atau klaster wilayah..."
            :disabled="isLoading"
            @keydown.enter.exact.prevent="sendQuestion()"
          ></textarea>
          <div class="composer-bottom">
            <span class="composer-hint"><span class="keycap">Enter</span> untuk mengirim</span>
            <button class="send-button" type="submit" :disabled="isLoading || !draft.trim()" aria-label="Kirim pertanyaan" title="Kirim pertanyaan">
              <LoaderCircle v-if="isLoading" :size="17" class="spin" />
              <Send v-else :size="16" />
              <span>{{ isLoading ? 'Memproses' : 'Kirim' }}</span>
            </button>
          </div>
        </form>
      </section>

      <aside class="inspector-panel" aria-label="Graph dan Cypher Inspector">
        <div class="inspector-heading">
          <div>
            <div class="eyebrow"><span class="eyebrow-line"></span> GRAPH INTELLIGENCE</div>
            <h2>Graph inspector</h2>
          </div>
          <span class="inspector-mark"><Activity :size="17" /></span>
        </div>

        <div class="inspector-scroll">
          <div v-if="!inspector" class="inspector-empty">
            <div class="inspector-empty-mark"><Waypoints :size="25" :stroke-width="1.5" /></div>
            <strong>Menunggu hasil penelusuran</strong>
            <p>Jalur, skor jaringan, dan query yang dijalankan akan muncul di sini.</p>
            <div class="inspector-empty-footer"><span>DATABASE</span><b>bdgteori</b></div>
          </div>

          <template v-else>
            <div class="trace-banner">
              <span class="trace-live"><span></span> HASIL TERBARU</span>
              <span class="trace-intent">{{ formatIntent(inspector.intent) }}</span>
            </div>

            <section v-if="routeRows.length || inspector.intent === 'KLASTER_DARURAT' || inspector.intent === 'RUJUKAN_BERJENJANG'" class="inspector-section route-section">
              <div class="inspector-section-heading">
                <span class="section-icon teal-icon"><MapPin :size="15" /></span>
                <div><h3>{{ inspector.intent === 'KLASTER_DARURAT' ? 'Rute darurat' : 'Rute rekomendasi' }}</h3><small>{{ routeRows.length }} jalur ditemukan</small></div>
              </div>
              <article v-for="(route, index) in routeRows" :key="`${route.rs_tujuan}-${index}`" class="route-card">
                <div class="route-card-top"><span class="route-number">0{{ index + 1 }}</span><span class="route-time"><Timer :size="13" /> {{ formatMinutes(route.total_waktu_menit) }}</span></div>
                <div v-if="route.jalur_rujukan" class="route-steps">
                  <template v-for="(stop, stopIndex) in route.jalur_rujukan" :key="`${stop}-${stopIndex}`">
                    <span class="route-stop" :class="{ 'stop-destination': stopIndex === route.jalur_rujukan.length - 1 }">
                      <span class="stop-dot"></span>{{ stop }}
                    </span>
                    <span v-if="stopIndex < route.jalur_rujukan.length - 1" class="route-connector"><ArrowDownRight :size="13" /></span>
                  </template>
                </div>
                <div class="route-card-foot"><span>{{ route.jumlah_hop ?? Math.max((route.jalur_rujukan?.length || 1) - 1, 0) }} lompatan</span><strong>{{ route.kelas_rs || 'Tujuan' }}</strong></div>
              </article>
              <div v-if="inspector.intent === 'KLASTER_DARURAT' && !routeRows.length" class="empty-result">Tidak ditemukan jalur ke Cath Lab aktif.</div>
              <div v-if="inspector.intent === 'RUJUKAN_BERJENJANG' && !routeRows.length" class="empty-result">Rute yang memenuhi syarat tidak ditemukan dalam jaringan graf.</div>
            </section>

            <section v-if="bottleneckRows.length" class="inspector-section">
              <div class="inspector-section-heading">
                <span class="section-icon coral-icon"><Activity :size="15" /></span>
                <div><h3>Titik limpahan</h3><small>Betweenness centrality</small></div>
              </div>
              <div class="ranking-list">
                <article v-for="(place, index) in bottleneckRows" :key="place.nama_faskes" class="ranking-item">
                  <span class="rank-number">{{ String(index + 1).padStart(2, '0') }}</span>
                  <div class="rank-copy"><strong>{{ place.nama_faskes }}</strong><small>{{ place.tipe_kelas }}</small></div>
                  <span class="rank-score">{{ Number(place.betweenness_score || 0).toFixed(2) }}</span>
                </article>
              </div>
            </section>

            <section v-if="clusterRows.length" class="inspector-section">
              <div class="inspector-section-heading">
                <span class="section-icon green-icon"><Network :size="15" /></span>
                <div><h3>Koridor wilayah</h3><small>{{ clusterRows.length }} klaster Louvain</small></div>
              </div>
              <div class="cluster-list">
                <article v-for="cluster in clusterRows" :key="cluster.komunitas_id" class="cluster-item">
                  <span class="cluster-id">{{ String(Number(cluster.komunitas_id) + 1).padStart(2, '0') }}</span>
                  <div class="cluster-copy"><strong>Klaster {{ Number(cluster.komunitas_id) + 1 }}</strong><small>{{ (cluster.anggota || []).slice(0, 3).join(' · ') }}{{ cluster.anggota?.length > 3 ? ` +${cluster.anggota.length - 3}` : '' }}</small></div>
                  <span class="cluster-count">{{ cluster.jumlah_faskes }}</span>
                </article>
              </div>
            </section>

            <section v-if="inspector.nearest_checks?.length" class="inspector-section">
              <div class="inspector-section-heading">
                <span class="section-icon amber-icon"><CircleAlert :size="15" /></span>
                <div><h3>Pemeriksaan terdekat</h3><small>Kendala dan kesiapan fasilitas</small></div>
              </div>
              <article v-for="check in inspector.nearest_checks" :key="check.nama_faskes" class="facility-check">
                <div class="facility-check-head"><strong>{{ check.nama_faskes }}</strong><span :class="check.mitra_bpjs ? 'bpjs-on' : 'bpjs-off'">{{ check.mitra_bpjs ? 'BPJS' : 'Non-BPJS' }}</span></div>
                <div class="facility-check-meta"><span>{{ check.tipe_kelas }}</span><span><Timer :size="12" /> {{ formatMinutes(check.waktu_tempuh_menit) }}</span></div>
                <div v-for="item in [...(check.alat || []), ...(check.spesialis || [])].filter(value => value?.nama)" :key="`${item.nama}-${item.status}`" class="readiness-row">
                  <span>{{ item.nama }}</span><b :class="item.status === 'Aktif' || item.status === 'Buka' ? 'ready' : 'blocked'">{{ item.status || 'Tidak tersedia' }}</b>
                </div>
                <p v-for="note in (check.catatan || []).filter(Boolean)" :key="note" class="facility-note">{{ note }}</p>
              </article>
            </section>

            <div v-if="inspector.notes_context?.length" class="notes-strip">
              <span class="notes-strip-icon"><Check :size="13" /></span>
              <span>{{ inspector.notes_context.length }} catatan operasional masuk ke konteks jawaban</span>
            </div>

            <details class="data-disclosure">
              <summary><span><Database :size="14" /> Cypher yang dijalankan</span><ChevronDown :size="15" /></summary>
              <div class="code-panel">
                <div class="code-panel-top"><span>READ QUERY</span><button type="button" @click="copyCypher" :aria-label="copied ? 'Cypher tersalin' : 'Salin Cypher'" :title="copied ? 'Tersalin' : 'Salin Cypher'"><Check v-if="copied" :size="14" /><Copy v-else :size="14" /></button></div>
                <pre><code>{{ inspector.cypher_used }}</code></pre>
              </div>
            </details>

            <details class="data-disclosure raw-disclosure">
              <summary><span><Waypoints :size="14" /> Data graf mentah</span><ChevronDown :size="15" /></summary>
              <pre class="raw-json">{{ JSON.stringify(inspector.graph_data, null, 2) }}</pre>
            </details>
          </template>
        </div>

        <footer class="inspector-footer">
          <span><span class="footer-dot"></span> GRAPH DATA</span>
          <span><strong>{{ overview.top_bottleneck }}</strong><small>top bottleneck</small></span>
        </footer>
      </aside>
    </main>
  </div>
</template>