const state = {
  account: null,
  plans: [],
  creditPacks: [],
  jobs: [],
  transactions: [],
  capabilities: { ffmpeg: false, yt_dlp: false, smart_analyzer: true },
  ownerMetrics: { total_revenue_idr: 0, total_jobs: 0, paid_orders: 0, pending_wa_orders: 0 },
  paymentConfig: { owner_wa_local: "089505823008", owner_wa_intl: "6289505823008" },
  sourceMode: "youtube",
  youtubeMeta: null,
  uploadedFile: null,
  activeJobId: null,
  editingJobId: null,
  editingClipId: null,
  pollTimer: null,
  checkoutTarget: null,
  lastWaOrder: null,
};

const els = {
  navTabs: document.querySelectorAll(".nav-tab"),
  views: document.querySelectorAll(".view"),
  planBadge: document.getElementById("planBadge"),
  creditCount: document.getElementById("creditCount"),
  openTopupBtn: document.getElementById("openTopupBtn"),
  statusYtDlp: document.getElementById("statusYtDlp"),
  statusFfmpeg: document.getElementById("statusFfmpeg"),
  engineHint: document.getElementById("engineHint"),
  sourceBtns: document.querySelectorAll(".source-btn"),
  panelYoutube: document.getElementById("panel-youtube"),
  panelUpload: document.getElementById("panel-upload"),
  youtubeUrlInput: document.getElementById("youtubeUrlInput"),
  checkYoutubeBtn: document.getElementById("checkYoutubeBtn"),
  youtubePreviewBox: document.getElementById("youtubePreviewBox"),
  ytThumb: document.getElementById("ytThumb"),
  ytTitle: document.getElementById("ytTitle"),
  ytAuthor: document.getElementById("ytAuthor"),
  ytDuration: document.getElementById("ytDuration"),
  dropZone: document.getElementById("dropZone"),
  videoFileInput: document.getElementById("videoFileInput"),
  uploadPreviewBox: document.getElementById("uploadPreviewBox"),
  uploadTitle: document.getElementById("uploadTitle"),
  uploadMeta: document.getElementById("uploadMeta"),
  aspectRatioSelect: document.getElementById("aspectRatioSelect"),
  clipLengthSelect: document.getElementById("clipLengthSelect"),
  styleSelect: document.getElementById("styleSelect"),
  framingSelect: document.getElementById("framingSelect"),
  captionStyleSelect: document.getElementById("captionStyleSelect"),
  clipCountSelect: document.getElementById("clipCountSelect"),
  studioAlert: document.getElementById("studioAlert"),
  generateBtn: document.getElementById("generateBtn"),
  activeJobBadge: document.getElementById("activeJobBadge"),
  analysisSummaryText: document.getElementById("analysisSummaryText"),
  openSharePageBtn: document.getElementById("openSharePageBtn"),
  copyShareLinkBtn: document.getElementById("copyShareLinkBtn"),
  downloadAllBtn: document.getElementById("downloadAllBtn"),
  shareBanner: document.getElementById("shareBanner"),
  shareLinkPreview: document.getElementById("shareLinkPreview"),
  copyShareBannerBtn: document.getElementById("copyShareBannerBtn"),
  progressContainer: document.getElementById("progressContainer"),
  progressText: document.getElementById("progressText"),
  progressPct: document.getElementById("progressPct"),
  progressFill: document.getElementById("progressFill"),
  stagePills: document.querySelectorAll("#stagePills .stage-pill"),
  emptyClipsState: document.getElementById("emptyClipsState"),
  clipsGrid: document.getElementById("clipsGrid"),
  jobsHistoryList: document.getElementById("jobsHistoryList"),
  plansGrid: document.getElementById("plansGrid"),
  packsGrid: document.getElementById("packsGrid"),
  kpiRevenue: document.getElementById("kpiRevenue"),
  kpiOrders: document.getElementById("kpiOrders"),
  kpiPendingWa: document.getElementById("kpiPendingWa"),
  kpiJobs: document.getElementById("kpiJobs"),
  kpiWaCard: document.getElementById("kpiWaCard"),
  pricingWaNumber: document.getElementById("pricingWaNumber"),
  ownerWaNumber: document.getElementById("ownerWaNumber"),
  pendingWaBadge: document.getElementById("pendingWaBadge"),
  pendingWaList: document.getElementById("pendingWaList"),
  txTableBody: document.getElementById("txTableBody"),
  clipModal: document.getElementById("clipModal"),
  closeClipModalBg: document.getElementById("closeClipModalBg"),
  closeClipModalBtn: document.getElementById("closeClipModalBtn"),
  modalClipTitle: document.getElementById("modalClipTitle"),
  modalClipMeta: document.getElementById("modalClipMeta"),
  modalPlayerArea: document.getElementById("modalPlayerArea"),
  modalCaptionBox: document.getElementById("modalCaptionBox"),
  modalEditorBox: document.getElementById("modalEditorBox"),
  editClipStart: document.getElementById("editClipStart"),
  editClipEnd: document.getElementById("editClipEnd"),
  editClipFraming: document.getElementById("editClipFraming"),
  editClipCaptionStyle: document.getElementById("editClipCaptionStyle"),
  editClipTitle: document.getElementById("editClipTitle"),
  rerenderClipBtn: document.getElementById("rerenderClipBtn"),
  rerenderStatus: document.getElementById("rerenderStatus"),
  modalActions: document.getElementById("modalActions"),
  checkoutModal: document.getElementById("checkoutModal"),
  closeCheckoutBg: document.getElementById("closeCheckoutBg"),
  closeCheckoutBtn: document.getElementById("closeCheckoutBtn"),
  checkoutItemName: document.getElementById("checkoutItemName"),
  checkoutItemPrice: document.getElementById("checkoutItemPrice"),
  checkoutStepForm: document.getElementById("checkoutStepForm"),
  checkoutStepWa: document.getElementById("checkoutStepWa"),
  buyerNameInput: document.getElementById("buyerNameInput"),
  buyerContactInput: document.getElementById("buyerContactInput"),
  paymentMethodSelect: document.getElementById("paymentMethodSelect"),
  confirmCheckoutBtn: document.getElementById("confirmCheckoutBtn"),
  instantDemoBtn: document.getElementById("instantDemoBtn"),
  waInvoiceCode: document.getElementById("waInvoiceCode"),
  waAdminDisplay: document.getElementById("waAdminDisplay"),
  openWaChatBtn: document.getElementById("openWaChatBtn"),
  copyWaNumberBtn: document.getElementById("copyWaNumberBtn"),
  copyWaMsgBtn: document.getElementById("copyWaMsgBtn"),
  goOwnerConfirmBtn: document.getElementById("goOwnerConfirmBtn"),
  toastContainer: document.getElementById("toastContainer"),
};

function formatIDR(amount) {
  return new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    maximumFractionDigits: 0,
  }).format(amount || 0);
}

function formatTime(sec) {
  const s = Math.max(0, Math.floor(sec || 0));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(msg) {
  if (!els.toastContainer) return;
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = msg;
  els.toastContainer.appendChild(el);
  setTimeout(() => el.remove(), 2800);
}

async function copyText(text, successMsg = "Tersalin ke clipboard!") {
  try {
    await navigator.clipboard.writeText(text);
    showToast(successMsg);
  } catch {
    showToast("Gagal menyalin otomatis, silakan salin manual.");
  }
}

function showAlert(msg, type = "error") {
  if (!msg) {
    els.studioAlert.classList.add("hidden");
    return;
  }
  els.studioAlert.textContent = msg;
  els.studioAlert.className = `alert ${type === "success" ? "success" : ""}`;
}

function switchView(viewName) {
  els.navTabs.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
  els.views.forEach((v) => {
    v.classList.toggle("active", v.id === `view-${viewName}`);
  });
}

async function apiJson(url, options = {}) {
  const resp = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const err = new Error(data.error || "Terjadi kesalahan server");
    err.status = resp.status;
    err.code = data.code;
    throw err;
  }
  return data;
}

async function loadBootstrap() {
  const data = await apiJson("/api/bootstrap");
  state.account = data.account;
  state.plans = data.plans;
  state.creditPacks = data.credit_packs;
  state.jobs = data.jobs;
  state.transactions = data.transactions;
  state.capabilities = data.capabilities;
  state.ownerMetrics = data.owner_metrics;
  if (data.payment_config) state.paymentConfig = data.payment_config;

  renderHeader();
  renderEngineStatus();
  renderPricing();
  renderOwnerDashboard();
  renderJobsHistory();

  if (state.jobs.length > 0) {
    const current = state.jobs.find((j) => j.id === state.activeJobId) || state.jobs[0];
    selectJob(current);
    if (current.status !== "completed" && !state.pollTimer) {
      startPollingJob(current.id);
    }
  }
}

function renderHeader() {
  if (!state.account) return;
  const planObj = state.plans.find((p) => p.id === state.account.plan_id);
  els.planBadge.textContent = planObj ? planObj.name : state.account.plan_id;
  els.creditCount.textContent = state.account.credits;
}

function renderEngineStatus() {
  const { yt_dlp, ffmpeg } = state.capabilities;
  els.statusYtDlp.textContent = yt_dlp ? "yt-dlp: Aktif" : "yt-dlp: Mode Preview";
  els.statusYtDlp.className = `engine-pill ${yt_dlp ? "ok" : "warn"}`;
  els.statusFfmpeg.textContent = ffmpeg ? "FFmpeg + AI Caption: Aktif" : "ffmpeg: Browser Clipper";
  els.statusFfmpeg.className = `engine-pill ${ffmpeg ? "ok" : "warn"}`;

  if (yt_dlp && ffmpeg) {
    els.engineHint.textContent =
      "Engine lengkap aktif: Auto-download YouTube, analisis transkrip + energi audio, blur-fit 9:16 & burned-in caption.";
  } else if (ffmpeg) {
    els.engineHint.textContent = "FFmpeg aktif untuk upload lokal + analisis audio otomatis.";
  } else {
    els.engineHint.textContent =
      "Mode Preview + Browser Clipper aktif. Install yt-dlp & ffmpeg untuk auto-download MP4 langsung dari YouTube.";
  }
}

function renderPricing() {
  const currentPlanId = state.account?.plan_id || "free";
  els.plansGrid.innerHTML = state.plans
    .map((plan) => {
      const isCurrent = plan.id === currentPlanId;
      return `
      <div class="card plan-card ${plan.popular ? "popular" : ""}">
        ${plan.popular ? '<span class="popular-ribbon">Paling Laris</span>' : ""}
        <div>
          <h3>${escapeHtml(plan.name)}</h3>
          <div class="plan-price">${plan.price_idr === 0 ? "Gratis" : formatIDR(plan.price_idr)}<span>${plan.price_idr > 0 ? " / bulan" : ""}</span></div>
          <ul class="plan-features">
            ${plan.features.map((f) => `<li>✅ ${escapeHtml(f)}</li>`).join("")}
          </ul>
        </div>
        <button
          class="btn ${isCurrent ? "btn-secondary" : "btn-primary"} btn-block checkout-trigger"
          data-kind="plan"
          data-id="${plan.id}"
          data-name="${escapeHtml(plan.name)}"
          data-price="${plan.price_idr}"
          ${isCurrent ? "disabled" : ""}
        >
          ${isCurrent ? "Paket Aktif Saat Ini" : plan.price_idr === 0 ? "Pilih Gratis" : "Upgrade Sekarang"}
        </button>
      </div>`;
    })
    .join("");

  els.packsGrid.innerHTML = state.creditPacks
    .map(
      (pack) => `
    <div class="card plan-card">
      <div>
        <span class="badge badge-plan">${escapeHtml(pack.bonus)}</span>
        <h3 style="margin: 10px 0 4px">${escapeHtml(pack.name)}</h3>
        <div class="plan-price">${formatIDR(pack.price_idr)}</div>
        <p class="muted-text">Setara untuk ${Math.floor(pack.credits / 5)} video panjang (5 kredit/video).</p>
      </div>
      <button
        class="btn btn-primary btn-block checkout-trigger"
        data-kind="pack"
        data-id="${pack.id}"
        data-name="Top-Up ${escapeHtml(pack.name)}"
        data-price="${pack.price_idr}"
      >
        Beli ${escapeHtml(pack.name)}
      </button>
    </div>`
    )
    .join("");

  document.querySelectorAll(".checkout-trigger").forEach((btn) => {
    btn.addEventListener("click", () => {
      openCheckoutModal({
        kind: btn.dataset.kind,
        item_id: btn.dataset.id,
        name: btn.dataset.name,
        price_idr: Number(btn.dataset.price),
      });
    });
  });
}

function renderOwnerDashboard() {
  const waNum = state.paymentConfig?.owner_wa_local || "089505823008";
  if (els.pricingWaNumber) els.pricingWaNumber.textContent = waNum;
  if (els.ownerWaNumber) els.ownerWaNumber.textContent = waNum;
  if (els.kpiWaCard) els.kpiWaCard.textContent = waNum;
  if (els.waAdminDisplay) els.waAdminDisplay.textContent = waNum;

  els.kpiRevenue.textContent = formatIDR(state.ownerMetrics.total_revenue_idr);
  els.kpiOrders.textContent = state.ownerMetrics.paid_orders;
  if (els.kpiPendingWa) els.kpiPendingWa.textContent = state.ownerMetrics.pending_wa_orders || 0;
  els.kpiJobs.textContent = state.jobs.length;

  const pendingWaTxs = state.transactions.filter((t) => t.status === "PENDING_WA");
  if (els.pendingWaBadge) els.pendingWaBadge.textContent = `${pendingWaTxs.length} Pending`;
  if (els.pendingWaList) {
    if (pendingWaTxs.length === 0) {
      els.pendingWaList.innerHTML = `<div class="muted-text">Belum ada pesanan WhatsApp yang menunggu konfirmasi.</div>`;
    } else {
      els.pendingWaList.innerHTML = pendingWaTxs
        .map(
          (tx) => `
        <div class="pending-wa-item">
          <div>
            <strong>${escapeHtml(tx.invoice_code || tx.id)} • ${escapeHtml(tx.description)}</strong>
            <div class="muted-text">${escapeHtml(tx.buyer_name || "User")} (${escapeHtml(tx.buyer_contact || "-")}) • ${escapeHtml(tx.payment_method)} • <strong>${formatIDR(tx.amount_idr)}</strong></div>
          </div>
          <div class="header-actions-row">
            <button class="btn btn-sm btn-primary confirm-wa-tx-btn" data-tx-id="${tx.id}" type="button">✅ Konfirmasi Lunas</button>
            <button class="btn btn-sm btn-secondary reject-wa-tx-btn" data-tx-id="${tx.id}" type="button">✕ Tolak</button>
          </div>
        </div>`
        )
        .join("");

      document.querySelectorAll(".confirm-wa-tx-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          btn.disabled = true;
          try {
            await apiJson("/api/billing/confirm", {
              method: "POST",
              body: JSON.stringify({ tx_id: btn.dataset.txId }),
            });
            await loadBootstrap();
            showToast("Pembayaran dikonfirmasi lunas! Kredit & paket aktif.");
          } catch (err) {
            showToast(err.message);
          }
        });
      });

      document.querySelectorAll(".reject-wa-tx-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          btn.disabled = true;
          try {
            await apiJson("/api/billing/reject", {
              method: "POST",
              body: JSON.stringify({ tx_id: btn.dataset.txId }),
            });
            await loadBootstrap();
            showToast("Pesanan ditandai dibatalkan.");
          } catch (err) {
            showToast(err.message);
          }
        });
      });
    }
  }

  els.txTableBody.innerHTML = state.transactions
    .map((tx) => {
      const sign = tx.credits_delta >= 0 ? `+${tx.credits_delta}` : `${tx.credits_delta}`;
      const badgeClass = tx.status === "PAID" ? "badge-paid" : tx.status === "PENDING_WA" ? "badge-warn" : "";
      return `
      <tr>
        <td><div>${escapeHtml(tx.description)}</div><div class="muted-text">${escapeHtml(tx.invoice_code || tx.id)}</div></td>
        <td>${escapeHtml(tx.payment_method)}</td>
        <td><strong>${sign}</strong></td>
        <td>${tx.amount_idr > 0 ? formatIDR(tx.amount_idr) : "-"}</td>
        <td><span class="badge ${badgeClass}">${escapeHtml(tx.status)}</span></td>
      </tr>`;
    })
    .join("");
}

function renderJobsHistory() {
  if (state.jobs.length === 0) {
    els.jobsHistoryList.innerHTML = `<div class="muted-text">Belum ada proyek auto-clip.</div>`;
    return;
  }
  els.jobsHistoryList.innerHTML = state.jobs
    .map(
      (job) => `
    <div class="job-item" data-job-id="${job.id}">
      <div class="job-item-top">
        <div class="job-item-title">${escapeHtml(job.title)}</div>
        <button class="job-del-btn" data-del-id="${job.id}" title="Hapus proyek" type="button">✕</button>
      </div>
      <div class="job-item-meta">
        <span>${job.source_type === "youtube" ? "YouTube" : "Upload"} • ${job.aspect_ratio}</span>
        <span>${job.clips.length} klip • ${job.status === "completed" ? "Selesai" : `${job.progress}%`}</span>
      </div>
    </div>`
    )
    .join("");

  document.querySelectorAll(".job-del-btn").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      const id = btn.dataset.delId;
      await fetch(`/api/jobs/${id}`, { method: "DELETE" });
      state.jobs = state.jobs.filter((j) => j.id !== id);
      if (state.activeJobId === id) {
        state.activeJobId = null;
        if (state.jobs.length > 0) selectJob(state.jobs[0]);
        else {
          els.clipsGrid.innerHTML = "";
          els.emptyClipsState.classList.remove("hidden");
          els.downloadAllBtn.classList.add("hidden");
          els.analysisSummaryText.textContent = "";
        }
      }
      renderJobsHistory();
    });
  });

  document.querySelectorAll(".job-item").forEach((el) => {
    el.addEventListener("click", () => {
      const found = state.jobs.find((j) => j.id === el.dataset.jobId);
      if (found) selectJob(found);
    });
  });
}

function selectJob(job) {
  state.activeJobId = job.id;
  els.activeJobBadge.textContent = `${job.aspect_ratio} • ${job.clips.length} Klip`;
  els.analysisSummaryText.textContent = job.analysis_summary || job.status_message || "";

  const shareUrl = `${window.location.origin}/dl/${job.id}`;
  const hasMp4 = (job.clips || []).some((c) => c.render_mode === "mp4" && c.file_url);
  if (job.status === "completed" && (job.clips || []).length > 0) {
    els.openSharePageBtn.href = `/dl/${job.id}`;
    els.openSharePageBtn.classList.remove("hidden");
    els.copyShareLinkBtn.classList.remove("hidden");
    els.shareBanner.classList.remove("hidden");
    els.shareLinkPreview.textContent = shareUrl;
  } else {
    els.openSharePageBtn.classList.add("hidden");
    els.copyShareLinkBtn.classList.add("hidden");
    els.shareBanner.classList.add("hidden");
  }

  if (hasMp4 && job.status === "completed") {
    els.downloadAllBtn.href = `/api/jobs/${job.id}/download-all`;
    els.downloadAllBtn.classList.remove("hidden");
  } else {
    els.downloadAllBtn.classList.add("hidden");
  }

  if (job.status !== "completed") {
    els.progressContainer.classList.remove("hidden");
    els.progressText.textContent = job.status_message || "Memproses...";
    els.progressPct.textContent = `${job.progress}%`;
    els.progressFill.style.width = `${job.progress}%`;
    if (els.stagePills) {
      const pct = Number(job.progress || 0);
      const pills = Array.from(els.stagePills);
      pills.forEach((pill, i) => {
        const min = Number(pill.dataset.min || 0);
        const nextMin = pills[i + 1] ? Number(pills[i + 1].dataset.min || 100) : 100;
        pill.classList.toggle("done", pct >= nextMin);
        pill.classList.toggle("active", pct >= min && pct < nextMin);
      });
    }
  } else {
    els.progressContainer.classList.add("hidden");
  }

  renderClips(job);
}

function renderClips(job) {
  const clips = job.clips || [];
  if (clips.length === 0) {
    els.emptyClipsState.classList.remove("hidden");
    els.clipsGrid.innerHTML = "";
    return;
  }
  els.emptyClipsState.classList.add("hidden");

  els.clipsGrid.innerHTML = clips
    .map(
      (clip) => `
    <div class="clip-card">
      <div>
        <div class="clip-top">
          <span class="score-badge">🔥 Skor ${clip.viral_score}</span>
          <span class="time-badge">${formatTime(clip.start_sec)} - ${formatTime(clip.end_sec)} (${clip.duration_sec}s)</span>
        </div>
        <div class="clip-title" style="margin-top:8px">#${clip.index} ${escapeHtml(clip.title)}</div>
        <div class="clip-hook" style="margin-top:4px">${escapeHtml(clip.hook)}</div>
        ${
          clip.caption_preview
            ? `<div class="clip-transcript-snippet">"${escapeHtml(clip.caption_preview.slice(0, 120))}${clip.caption_preview.length > 120 ? "..." : ""}"</div>`
            : ""
        }
        <div class="clip-tags" style="margin-top:10px">
          ${(clip.tags || []).map((t) => `<span class="clip-tag">${escapeHtml(t)}</span>`).join("")}
        </div>
      </div>
      <div class="clip-actions">
        <button class="btn btn-secondary btn-sm preview-clip-btn" data-clip-id="${clip.clip_id}" style="flex:1">
          ▶ Preview & Edit
        </button>
        ${
          clip.render_mode === "mp4" && clip.file_url
            ? `<a class="btn btn-primary btn-sm" href="${clip.file_url}?download=1" style="flex:1">⬇ Download MP4</a>
               <button class="btn btn-secondary btn-sm copy-clip-link-btn" data-url="${clip.file_url}?download=1" title="Salin link download MP4" type="button">🔗</button>`
            : `<button class="btn btn-primary btn-sm preview-clip-btn" data-clip-id="${clip.clip_id}" style="flex:1">⬇ Ekspor</button>`
        }
      </div>
    </div>`
    )
    .join("");

  document.querySelectorAll(".preview-clip-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const clip = job.clips.find((c) => c.clip_id === btn.dataset.clipId);
      if (clip) openClipModal(job, clip);
    });
  });

  document.querySelectorAll(".copy-clip-link-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      copyText(`${window.location.origin}${btn.dataset.url}`, "Link download MP4 klip disalin!");
    });
  });
}

function openClipModal(job, clip) {
  state.editingJobId = job.id;
  state.editingClipId = clip.clip_id;
  els.modalClipTitle.textContent = `#${clip.index} ${clip.title}`;
  els.modalClipMeta.textContent = `Segmen ${formatTime(clip.start_sec)} - ${formatTime(clip.end_sec)} (${clip.duration_sec} detik) • Rasio ${job.aspect_ratio}`;
  els.modalCaptionBox.textContent = `Transkrip / Hook: ${clip.caption_preview}`;
  els.modalPlayerArea.innerHTML = "";
  els.modalActions.innerHTML = "";
  els.rerenderStatus.textContent = "";

  if (clip.render_mode === "mp4" && clip.file_url) {
    els.modalEditorBox.classList.remove("hidden");
    els.editClipStart.value = clip.start_sec;
    els.editClipEnd.value = clip.end_sec;
    els.editClipTitle.value = clip.title;
    els.editClipFraming.value = job.framing || "blur_fit";
    els.editClipCaptionStyle.value = job.caption_style || "hormozi";

    const video = document.createElement("video");
    video.controls = true;
    video.autoplay = true;
    video.src = `${clip.file_url}?t=${Date.now()}`;
    els.modalPlayerArea.appendChild(video);

    const dl = document.createElement("a");
    dl.className = "btn btn-primary";
    dl.href = `${clip.file_url}?download=1`;
    dl.textContent = "⬇ Download Klip MP4";
    els.modalActions.appendChild(dl);

    const copyMp4Btn = document.createElement("button");
    copyMp4Btn.className = "btn btn-secondary";
    copyMp4Btn.type = "button";
    copyMp4Btn.textContent = "🔗 Salin Link Download";
    copyMp4Btn.addEventListener("click", () => {
      copyText(`${window.location.origin}${clip.file_url}?download=1`, "Link download MP4 disalin!");
    });
    els.modalActions.appendChild(copyMp4Btn);

    if (clip.social_caption) {
      const copyCapBtn = document.createElement("button");
      copyCapBtn.className = "btn btn-secondary";
      copyCapBtn.type = "button";
      copyCapBtn.textContent = "📋 Salin Caption + Hashtag";
      copyCapBtn.addEventListener("click", () => {
        copyText(clip.social_caption, "Caption & hashtag siap tempel di TikTok/Reels!");
      });
      els.modalActions.appendChild(copyCapBtn);
    }
  } else if (job.source_type === "upload" && clip.file_url) {
    els.modalEditorBox.classList.add("hidden");
    const video = document.createElement("video");
    video.controls = true;
    video.src = clip.file_url;
    video.addEventListener("loadedmetadata", () => {
      video.currentTime = clip.start_sec;
      video.play().catch(() => {});
    });
    video.addEventListener("timeupdate", () => {
      if (video.currentTime >= clip.end_sec) {
        video.currentTime = clip.start_sec;
      }
    });
    els.modalPlayerArea.appendChild(video);

    const exportBtn = document.createElement("button");
    exportBtn.className = "btn btn-primary";
    exportBtn.textContent = `✂️ Potong & Download Klip (${job.aspect_ratio} WebM)`;
    exportBtn.addEventListener("click", () => exportBrowserClip(job, clip, exportBtn));
    els.modalActions.appendChild(exportBtn);
  } else if (job.youtube_id) {
    els.modalEditorBox.classList.add("hidden");
    const iframe = document.createElement("iframe");
    iframe.allow = "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture";
    iframe.allowFullscreen = true;
    iframe.src = `https://www.youtube.com/embed/${job.youtube_id}?start=${clip.start_sec}&end=${clip.end_sec}&autoplay=1&rel=0`;
    els.modalPlayerArea.appendChild(iframe);

    const ytLinkBtn = document.createElement("a");
    ytLinkBtn.className = "btn btn-secondary";
    ytLinkBtn.target = "_blank";
    ytLinkBtn.rel = "noopener noreferrer";
    ytLinkBtn.href = `https://www.youtube.com/watch?v=${job.youtube_id}&t=${clip.start_sec}s`;
    ytLinkBtn.textContent = "🔗 Buka di YouTube pada Menit Ini";
    els.modalActions.appendChild(ytLinkBtn);

    const copyCmdBtn = document.createElement("button");
    copyCmdBtn.className = "btn btn-primary";
    copyCmdBtn.textContent = "📋 Salin Perintah FFmpeg/yt-dlp";
    copyCmdBtn.addEventListener("click", async () => {
      const cmd = `yt-dlp -f "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]" --download-sections "*${clip.start_sec}-${clip.end_sec}" "https://www.youtube.com/watch?v=${job.youtube_id}" -o "${clip.clip_id}.mp4"`;
      await navigator.clipboard.writeText(cmd).catch(() => {});
      copyCmdBtn.textContent = "✅ Perintah Disalin!";
    });
    els.modalActions.appendChild(copyCmdBtn);
  }

  els.clipModal.classList.remove("hidden");
}

async function exportBrowserClip(job, clip, btn) {
  const originalText = btn.textContent;
  btn.disabled = true;
  btn.textContent = "⏳ Merender klip di browser...";

  try {
    const srcVideo = document.createElement("video");
    srcVideo.src = clip.file_url;
    srcVideo.crossOrigin = "anonymous";
    srcVideo.muted = false;

    await new Promise((resolve, reject) => {
      srcVideo.onloadedmetadata = resolve;
      srcVideo.onerror = () => reject(new Error("Gagal memuat file video"));
    });

    const canvas = document.createElement("canvas");
    if (job.aspect_ratio === "9:16") {
      canvas.width = 540;
      canvas.height = 960;
    } else if (job.aspect_ratio === "1:1") {
      canvas.width = 720;
      canvas.height = 720;
    } else {
      canvas.width = 960;
      canvas.height = 540;
    }

    const ctx = canvas.getContext("2d");
    const stream = canvas.captureStream(30);
    if (srcVideo.captureStream) {
      const vStream = srcVideo.captureStream();
      vStream.getAudioTracks().forEach((t) => stream.addTrack(t));
    }

    const recorder = new MediaRecorder(stream, { mimeType: "video/webm" });
    const chunks = [];
    recorder.ondataavailable = (e) => {
      if (e.data.size > 0) chunks.push(e.data);
    };

    const donePromise = new Promise((resolve) => {
      recorder.onstop = resolve;
    });

    srcVideo.currentTime = clip.start_sec;
    await new Promise((r) => {
      srcVideo.onseeked = r;
    });

    const showWatermark = state.account?.plan_id === "free";
    recorder.start();
    await srcVideo.play();

    const drawLoop = () => {
      if (srcVideo.paused || srcVideo.ended || srcVideo.currentTime >= clip.end_sec) {
        srcVideo.pause();
        if (recorder.state === "recording") recorder.stop();
        return;
      }

      const vw = srcVideo.videoWidth || 1280;
      const vh = srcVideo.videoHeight || 720;
      const targetRatio = canvas.width / canvas.height;
      const srcRatio = vw / vh;

      let sx = 0,
        sy = 0,
        sw = vw,
        sh = vh;
      if (srcRatio > targetRatio) {
        sw = vh * targetRatio;
        sx = (vw - sw) / 2;
      } else {
        sh = vw / targetRatio;
        sy = (vh - sh) / 2;
      }

      ctx.drawImage(srcVideo, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height);

      // Caption overlay bar
      ctx.fillStyle = "rgba(0, 0, 0, 0.58)";
      ctx.fillRect(20, canvas.height - 96, canvas.width - 40, 62);
      ctx.fillStyle = "#ffffff";
      ctx.font = "bold 20px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(clip.title.slice(0, 34), canvas.width / 2, canvas.height - 58);

      if (showWatermark) {
        ctx.fillStyle = "rgba(255, 255, 255, 0.72)";
        ctx.font = "bold 14px sans-serif";
        ctx.textAlign = "right";
        ctx.fillText("ClipCuan.ai (Free)", canvas.width - 16, 28);
      }

      const elapsed = Math.max(0, srcVideo.currentTime - clip.start_sec);
      const pct = Math.min(100, Math.round((elapsed / Math.max(1, clip.duration_sec)) * 100));
      btn.textContent = `⏳ Merender ${pct}%...`;
      requestAnimationFrame(drawLoop);
    };

    requestAnimationFrame(drawLoop);
    await donePromise;

    const blob = new Blob(chunks, { type: "video/webm" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${clip.clip_id}_${job.aspect_ratio.replace(":", "x")}.webm`;
    a.click();
    btn.textContent = "✅ Klip Terunduh!";
  } catch (err) {
    btn.textContent = originalText;
    alert(`Gagal render di browser: ${err.message}`);
  } finally {
    btn.disabled = false;
  }
}

function closeClipModal() {
  els.clipModal.classList.add("hidden");
  els.modalPlayerArea.innerHTML = "";
}

function openCheckoutModal(target) {
  state.checkoutTarget = target;
  state.lastWaOrder = null;
  els.checkoutItemName.textContent = target.name;
  els.checkoutItemPrice.textContent = target.price_idr === 0 ? "Gratis" : formatIDR(target.price_idr);
  if (els.buyerNameInput && !els.buyerNameInput.value) {
    els.buyerNameInput.value = state.account?.name || "";
  }
  if (els.buyerContactInput && !els.buyerContactInput.value) {
    els.buyerContactInput.value = state.account?.email || "";
  }
  els.checkoutStepForm.classList.remove("hidden");
  els.checkoutStepWa.classList.add("hidden");
  els.checkoutModal.classList.remove("hidden");
}

function closeCheckoutModal() {
  els.checkoutModal.classList.add("hidden");
  state.checkoutTarget = null;
  state.lastWaOrder = null;
}

async function checkYoutubeUrl() {
  const url = els.youtubeUrlInput.value.trim();
  if (!url) {
    showAlert("Masukkan link YouTube terlebih dahulu.");
    return;
  }
  showAlert("");
  els.checkYoutubeBtn.disabled = true;
  els.checkYoutubeBtn.textContent = "Mengecek...";
  try {
    const data = await apiJson("/api/youtube/info", {
      method: "POST",
      body: JSON.stringify({ url }),
    });
    state.youtubeMeta = data.video;
    els.ytThumb.src = data.video.thumbnail_url;
    els.ytTitle.textContent = data.video.title;
    els.ytAuthor.textContent = `Channel: ${data.video.author}`;
    els.ytDuration.textContent = `Durasi: ${formatTime(data.video.duration_sec)}`;
    els.youtubePreviewBox.classList.remove("hidden");
  } catch (err) {
    showAlert(err.message);
  } finally {
    els.checkYoutubeBtn.disabled = false;
    els.checkYoutubeBtn.textContent = "Cek Video";
  }
}

async function handleFileUpload(file) {
  if (!file) return;
  showAlert("");
  els.uploadTitle.textContent = `Mengunggah ${file.name}...`;
  els.uploadMeta.textContent = `${(file.size / (1024 * 1024)).toFixed(1)} MB`;
  els.uploadPreviewBox.classList.remove("hidden");

  try {
    const resp = await fetch("/api/upload", {
      method: "POST",
      headers: { "X-Filename": file.name },
      body: file,
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || "Upload gagal");

    // Probe actual duration via local ObjectURL if ffprobe is absent
    const localDuration = await new Promise((resolve) => {
      const v = document.createElement("video");
      v.preload = "metadata";
      v.onloadedmetadata = () => {
        URL.revokeObjectURL(v.src);
        resolve(Math.round(v.duration || data.duration_sec));
      };
      v.onerror = () => resolve(data.duration_sec);
      v.src = URL.createObjectURL(file);
    });

    state.uploadedFile = { ...data, duration_sec: localDuration };
    els.uploadTitle.textContent = data.title;
    els.uploadMeta.textContent = `Siap dipotong • Durasi ${formatTime(localDuration)}`;
  } catch (err) {
    state.uploadedFile = null;
    showAlert(err.message);
  }
}

async function createAutoClipJob() {
  showAlert("");
  const payload = {
    source_type: state.sourceMode,
    aspect_ratio: els.aspectRatioSelect.value,
    clip_length: els.clipLengthSelect.value,
    style: els.styleSelect.value,
    framing: els.framingSelect.value,
    caption_style: els.captionStyleSelect.value,
    clip_count: Number(els.clipCountSelect.value || 0),
  };

  if (state.sourceMode === "youtube") {
    const url = els.youtubeUrlInput.value.trim();
    if (!url) {
      showAlert("Tempel link YouTube terlebih dahulu.");
      return;
    }
    payload.url = url;
    if (state.youtubeMeta) {
      payload.title = state.youtubeMeta.title;
      payload.author = state.youtubeMeta.author;
      payload.thumbnail_url = state.youtubeMeta.thumbnail_url;
      payload.duration_sec = state.youtubeMeta.duration_sec;
    }
  } else {
    if (!state.uploadedFile) {
      showAlert("Pilih atau tarik file video terlebih dahulu.");
      return;
    }
    payload.file_id = state.uploadedFile.file_id;
    payload.title = state.uploadedFile.title;
    payload.duration_sec = state.uploadedFile.duration_sec;
  }

  els.generateBtn.disabled = true;
  els.generateBtn.textContent = "⏳ Memulai Auto-Clip...";

  try {
    const data = await apiJson("/api/jobs/create", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    state.account = data.account;
    renderHeader();

    state.jobs.unshift(data.job);
    renderJobsHistory();
    selectJob(data.job);
    startPollingJob(data.job.id);
  } catch (err) {
    showAlert(err.message);
    if (err.code === "INSUFFICIENT_CREDITS") {
      setTimeout(() => switchView("pricing"), 900);
    }
  } finally {
    els.generateBtn.disabled = false;
    els.generateBtn.textContent = "✨ Buat Auto-Clip Sekarang (5 Kredit)";
  }
}

function startPollingJob(jobId) {
  if (state.pollTimer) clearInterval(state.pollTimer);
  state.pollTimer = setInterval(async () => {
    try {
      const data = await apiJson(`/api/jobs/${jobId}`);
      const updated = data.job;
      const idx = state.jobs.findIndex((j) => j.id === jobId);
      if (idx >= 0) state.jobs[idx] = updated;
      if (state.activeJobId === jobId) selectJob(updated);
      renderJobsHistory();

      if (updated.status === "completed") {
        clearInterval(state.pollTimer);
        state.pollTimer = null;
        await loadBootstrap();
      }
    } catch {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }, 900);
}

// Event Bindings
els.navTabs.forEach((tab) => {
  tab.addEventListener("click", () => switchView(tab.dataset.view));
});

els.openTopupBtn.addEventListener("click", () => switchView("pricing"));

els.sourceBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    state.sourceMode = btn.dataset.source;
    els.sourceBtns.forEach((b) => b.classList.toggle("active", b === btn));
    els.panelYoutube.classList.toggle("active", state.sourceMode === "youtube");
    els.panelUpload.classList.toggle("active", state.sourceMode === "upload");
    showAlert("");
  });
});

document.querySelectorAll(".sample-link").forEach((btn) => {
  btn.addEventListener("click", () => {
    els.youtubeUrlInput.value = btn.dataset.url;
    checkYoutubeUrl();
  });
});

els.checkYoutubeBtn.addEventListener("click", checkYoutubeUrl);
els.generateBtn.addEventListener("click", createAutoClipJob);

els.dropZone.addEventListener("click", () => els.videoFileInput.click());
els.videoFileInput.addEventListener("change", (e) => handleFileUpload(e.target.files[0]));
els.dropZone.addEventListener("dragover", (e) => {
  e.preventDefault();
  els.dropZone.classList.add("dragover");
});
els.dropZone.addEventListener("dragleave", () => els.dropZone.classList.remove("dragover"));
els.dropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  els.dropZone.classList.remove("dragover");
  handleFileUpload(e.dataTransfer.files[0]);
});

els.closeClipModalBtn.addEventListener("click", closeClipModal);
els.closeClipModalBg.addEventListener("click", closeClipModal);

els.rerenderClipBtn.addEventListener("click", async () => {
  if (!state.editingJobId || !state.editingClipId) return;
  els.rerenderClipBtn.disabled = true;
  els.rerenderStatus.textContent = "Merender ulang klip dengan FFmpeg...";
  try {
    const data = await apiJson(
      `/api/jobs/${state.editingJobId}/clips/${state.editingClipId}/rerender`,
      {
        method: "POST",
        body: JSON.stringify({
          start_sec: Number(els.editClipStart.value),
          end_sec: Number(els.editClipEnd.value),
          title: els.editClipTitle.value,
          framing: els.editClipFraming.value,
          caption_style: els.editClipCaptionStyle.value,
        }),
      }
    );
    const idx = state.jobs.findIndex((j) => j.id === state.editingJobId);
    if (idx >= 0) state.jobs[idx] = data.job;
    selectJob(data.job);
    openClipModal(data.job, data.clip);
    els.rerenderStatus.textContent = "✅ Klip berhasil dirender ulang!";
  } catch (err) {
    els.rerenderStatus.textContent = `❌ ${err.message}`;
  } finally {
    els.rerenderClipBtn.disabled = false;
  }
});
els.closeCheckoutBtn.addEventListener("click", closeCheckoutModal);
els.closeCheckoutBg.addEventListener("click", closeCheckoutModal);

function copyActiveShareUrl() {
  if (!state.activeJobId) return;
  copyText(`${window.location.origin}/dl/${state.activeJobId}`, "Link halaman download disalin!");
}

els.copyShareLinkBtn.addEventListener("click", copyActiveShareUrl);
els.copyShareBannerBtn.addEventListener("click", copyActiveShareUrl);

async function submitCheckout(mode) {
  if (!state.checkoutTarget) return;
  const isInstant = mode === "demo_instant" || state.checkoutTarget.price_idr === 0;
  const activeBtn = isInstant ? els.instantDemoBtn : els.confirmCheckoutBtn;
  activeBtn.disabled = true;
  try {
    const res = await apiJson("/api/billing/checkout", {
      method: "POST",
      body: JSON.stringify({
        kind: state.checkoutTarget.kind,
        item_id: state.checkoutTarget.item_id,
        payment_method: els.paymentMethodSelect.value,
        buyer_name: els.buyerNameInput.value.trim(),
        buyer_contact: els.buyerContactInput.value.trim(),
        mode: isInstant ? "demo_instant" : "whatsapp",
      }),
    });
    await loadBootstrap();

    if (isInstant) {
      closeCheckoutModal();
      showAlert("Pembayaran berhasil! Kredit & paket telah aktif di akun Anda.", "success");
      showToast("Paket & kredit berhasil diaktifkan!");
      switchView("studio");
    } else {
      state.lastWaOrder = res;
      els.waInvoiceCode.textContent = res.invoice_code;
      els.waAdminDisplay.textContent = res.owner_wa_local;
      els.openWaChatBtn.href = res.wa_url;
      els.openWaChatBtn.textContent = `💬 Kirim Order & Bayar ke WA ${res.owner_wa_local}`;
      els.checkoutStepForm.classList.add("hidden");
      els.checkoutStepWa.classList.remove("hidden");
      showToast(`Invoice ${res.invoice_code} dibuat! Silakan lanjut ke WhatsApp.`);
    }
  } catch (err) {
    showToast(err.message);
  } finally {
    activeBtn.disabled = false;
  }
}

els.confirmCheckoutBtn.addEventListener("click", () => submitCheckout("whatsapp"));
els.instantDemoBtn.addEventListener("click", () => submitCheckout("demo_instant"));

els.copyWaNumberBtn.addEventListener("click", () => {
  const num = state.lastWaOrder?.owner_wa_local || state.paymentConfig.owner_wa_local || "089505823008";
  copyText(num, `Nomor WA Admin (${num}) disalin!`);
});

els.copyWaMsgBtn.addEventListener("click", () => {
  if (state.lastWaOrder?.wa_message) {
    copyText(state.lastWaOrder.wa_message, "Format pesan order WhatsApp disalin!");
  }
});

els.goOwnerConfirmBtn.addEventListener("click", () => {
  closeCheckoutModal();
  switchView("owner");
});

loadBootstrap().catch((err) => {
  showAlert(`Gagal terhubung ke backend: ${err.message}`);
});
