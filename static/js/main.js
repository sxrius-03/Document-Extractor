document.addEventListener("DOMContentLoaded", () => {
  // Global State
  let currentConfig = { device: "auto" };
  let hardwareDiagnostics = { cuda_available: false, gpu_name: null, vram_total_gb: null, vram_free_gb: null, docling_available: false, torch_available: false };
  let recentExtractions = [];
  let activeExtractionId = null;
  let pendingFiles = [];

  // DOM Elements
  const dropZone = document.getElementById("drop-zone");
  const fileInput = document.getElementById("file-input");
  const historyContainer = document.getElementById("history-container");
  const historyEmpty = document.getElementById("history-empty");
  
  const viewerDocTitle = document.getElementById("viewer-doc-title");
  const viewerDocMeta = document.getElementById("viewer-doc-meta");
  const viewerActions = document.getElementById("viewer-actions");
  const markdownRenderer = document.getElementById("markdown-renderer");
  
  const copyBtn = document.getElementById("copy-btn");
  const downloadBtn = document.getElementById("download-btn");
  
  const openConfigBtn = document.getElementById("open-config-btn");
  const closeConfigBtn = document.getElementById("close-config-btn");
  const configModalOverlay = document.getElementById("config-modal-overlay");
  const saveConfigBtn = document.getElementById("save-config-btn");
  const cancelConfigBtn = document.getElementById("cancel-config-btn");
  
  const pendingFilesContainer = document.getElementById("pending-files-container");
  const pendingFilesList = document.getElementById("pending-files-list");
  const btnStartConversion = document.getElementById("btn-start-conversion");
  const extractionTerminal = document.getElementById("extraction-terminal");
  const terminalOutput = document.getElementById("terminal-output");
  const cancelExtractionBtn = document.getElementById("cancel-extraction-btn");
  
  // New cfg-modal device cards
  const deviceCards = document.querySelectorAll(".cfg-device-card");
  
  const diagTorch = document.getElementById("diag-torch");
  const diagCuda = document.getElementById("diag-cuda");
  const diagDocling = document.getElementById("diag-docling");
  const gpuDetectRow = document.getElementById("gpu-detect-row");
  const gpuDetectedName = document.getElementById("gpu-detected-name");
  
  const globalStatusDot = document.getElementById("global-status-dot");
  const globalStatusText = document.getElementById("global-status-text");
  
  const toast = document.getElementById("app-toast");
  const toastText = document.getElementById("toast-text");
  const toastIcon = document.getElementById("toast-icon");

  // ── Sidebar tab navigation ──
  const SECTION_META = {
    hardware: { title: "Hardware Acceleration",  subtitle: "Configure processing device & diagnostics" },
    output:   { title: "Output Folder",           subtitle: "Where markdown & images are saved" },
    engine:   { title: "Engine Settings",         subtitle: "CPU thread allocation & memory" }
  };

  function switchCfgSection(sectionId) {
    // Update nav items
    document.querySelectorAll(".cfg-nav-item").forEach(btn => {
      btn.classList.toggle("active", btn.dataset.section === sectionId);
    });
    // Show/hide sections
    ["hardware", "output", "engine"].forEach(id => {
      const el = document.getElementById(`section-${id}`);
      if (el) el.style.display = (id === sectionId) ? "" : "none";
    });
    // Update header
    const meta = SECTION_META[sectionId];
    if (meta) {
      const titleEl = document.getElementById("modal-title");
      const subEl = document.querySelector(".cfg-subtitle");
      if (titleEl) titleEl.textContent = meta.title;
      if (subEl)   subEl.textContent   = meta.subtitle;
    }
  }

  document.querySelectorAll(".cfg-nav-item").forEach(btn => {
    btn.addEventListener("click", () => switchCfgSection(btn.dataset.section));
  });

  // Load Initial Configurations
  fetchConfig();

  // --- Folder Selection ---
  async function selectFolder(inputId) {
    try {
      const response = await fetch("/api/select-folder");
      const data = await response.json();
      if (!response.ok || !data.success) {
        showToast(data.error || "Failed to validate directory", "danger", "alert-triangle");
        return;
      }
      if (data.path) {
        document.getElementById(inputId).value = data.path;
        updateImgPathPreview(data.path);
      }
    } catch (err) {
      showToast("Failed to open folder selector", "danger", "alert-circle");
    }
  }

  function updateImgPathPreview(mdPath) {
    const previewEl = document.getElementById("cfg-img-path-preview");
    if (!previewEl) return;
    if (mdPath) {
      // Show the derived path using OS separator
      const sep = mdPath.includes("\\") ? "\\" : "/";
      previewEl.textContent = mdPath + sep + "_imagens" + sep;
    } else {
      previewEl.textContent = "pasta_principal/_imagens/";
    }
  }

  document.getElementById("select-md-btn")?.addEventListener("click", (e) => {
    e.preventDefault();
    selectFolder("config-md-path");
  });

  // --- Modal Config Management ---
  function closeModal() {
    configModalOverlay.classList.remove("active");
  }

  openConfigBtn.addEventListener("click", () => {
    // Reset to Hardware section on open
    switchCfgSection("hardware");
    // Populate form values from current config
    setSelectedDeviceCard(currentConfig.device || "auto");
    const mdPathInput = document.getElementById("config-md-path");
    if (mdPathInput) {
      mdPathInput.value = currentConfig.md_path || "";
      updateImgPathPreview(currentConfig.md_path || "");
    }
    const threadsSlider = document.getElementById("config-threads");
    if (threadsSlider) {
      threadsSlider.value = currentConfig.num_threads || 4;
      document.getElementById("thread-count-display").textContent = threadsSlider.value;
    }
    updateMemoryCostHint();
    updateDiagnosticsUI();
    configModalOverlay.classList.add("active");
  });

  closeConfigBtn.addEventListener("click", closeModal);
  cancelConfigBtn?.addEventListener("click", closeModal);

  // Close modal when clicking on outer backdrop
  configModalOverlay.addEventListener("click", (e) => {
    if (e.target === configModalOverlay) closeModal();
  });

  // Thread slider
  const threadsSlider = document.getElementById("config-threads");
  if (threadsSlider) {
    threadsSlider.addEventListener("input", (e) => {
      document.getElementById("thread-count-display").textContent = e.target.value;
      updateMemoryCostHint();
    });
  }

  // Device card clicks
  deviceCards.forEach(card => {
    card.addEventListener("click", () => {
      setSelectedDeviceCard(card.getAttribute("data-device"));
    });
  });

  function setSelectedDeviceCard(device) {
    deviceCards.forEach(card => {
      card.classList.remove("selected");
      const radio = card.querySelector("input[type='radio']");
      if (radio) radio.checked = false;
    });
    const activeCard = document.getElementById(`opt-${device}`);
    if (activeCard) {
      activeCard.classList.add("selected");
      const radio = activeCard.querySelector("input[type='radio']");
      if (radio) radio.checked = true;
    }
    updateMemoryCostHint();
  }

  // Legacy alias used by updateMemoryCostHint
  function setSelectedDeviceOption(device) { setSelectedDeviceCard(device); }

  /**
   * Updates the memory cost hint below the thread slider.
   * When GPU (or AUTO with CUDA) is selected, shows VRAM usage (~2 GB fixed for GPU inference).
   * When CPU is selected, shows RAM cost (1.5 GB per thread).
   */
  function updateMemoryCostHint() {
    const selectedRadio = document.querySelector("input[name='device']:checked");
    const device = selectedRadio ? selectedRadio.value : (currentConfig.device || "auto");
    const cuda = hardwareDiagnostics.cuda_available;

    const isGpuMode = device === "gpu" || (device === "auto" && cuda);

    const labelEl = document.getElementById("mem-cost-label");
    const costEl = document.getElementById("ram-cost-display");
    const descEl = document.getElementById("mem-cost-desc");

    if (!labelEl || !costEl || !descEl) return;

    if (isGpuMode && cuda) {
      // GPU mode: VRAM cost is fixed (~2 GB for Docling's AI models)
      const vramTotal = hardwareDiagnostics.vram_total_gb;
      const vramFree = hardwareDiagnostics.vram_free_gb;
      labelEl.textContent = "VRAM";
      costEl.textContent = "~2.0 GB";
      if (vramTotal !== null && vramFree !== null) {
        descEl.textContent = `(fixed, GPU models) — ${vramFree} GB free of ${vramTotal} GB total`;
      } else {
        descEl.textContent = "(fixed, GPU models)";
      }
    } else {
      // CPU mode: RAM cost scales with threads
      const threads = parseInt(document.getElementById("config-threads")?.value || currentConfig.num_threads || 4);
      labelEl.textContent = "RAM";
      costEl.textContent = `~${(threads * 1.5).toFixed(1)} GB`;
      descEl.textContent = "(1.5 GB per thread)";
    }
  }

  saveConfigBtn.addEventListener("click", async () => {
    const selectedRadio = document.querySelector("input[name='device']:checked");
    if (!selectedRadio) return;

    const deviceChoice = selectedRadio.value;
    try {
      saveConfigBtn.disabled = true;
      saveConfigBtn.innerHTML = `<span>Saving...</span>`;
      
      const mdPath = document.getElementById("config-md-path").value;
      // img_path is always empty — backend auto-derives <md_path>/_imagens/
      const numThreads = document.getElementById("config-threads") ? document.getElementById("config-threads").value : 4;
      
      const response = await fetch("/api/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ device: deviceChoice, md_path: mdPath, img_path: "", num_threads: numThreads })
      });
      
      const data = await response.json();
      if (data.success) {
        currentConfig = data.config;
        hardwareDiagnostics = data.hardware_status;
        
        updateGlobalStatusIndicator();
        showToast("Settings updated successfully!", "success", "check");
        closeModal();
      } else {
        showToast(data.error || "Failed to update configuration", "danger", "alert-triangle");
      }
    } catch (err) {
      showToast("Server communication error occurred", "danger", "wifi-off");
    } finally {
      saveConfigBtn.disabled = false;
      saveConfigBtn.innerHTML = `<i data-lucide="check"></i> Save Changes`;
      lucide.createIcons();
    }
  });

  async function fetchConfig() {
    try {
      const response = await fetch("/api/config");
      const data = await response.json();
      if (data.success) {
        currentConfig = data.config;
        hardwareDiagnostics = data.hardware_status;
        
        updateGlobalStatusIndicator();
        updateDiagnosticsUI();
      }
    } catch (err) {
      console.error("Error fetching project settings:", err);
    }
  }

  function updateGlobalStatusIndicator() {
    // Reset dot classes
    globalStatusDot.className = "status-dot";
    
    const dev = currentConfig.device;
    const cuda = hardwareDiagnostics.cuda_available;

    if (dev === "gpu" || (dev === "auto" && cuda)) {
      if (cuda) {
        globalStatusDot.classList.add("active-gpu");
        globalStatusText.textContent = "GPU Enabled";
        globalStatusText.style.color = "var(--color-accent)";
      } else {
        globalStatusDot.classList.add("active-cpu");
        globalStatusText.textContent = "CPU Fallback";
        globalStatusText.style.color = "var(--color-warning)";
      }
    } else {
      globalStatusDot.classList.add("active-cpu");
      globalStatusText.textContent = "CPU Mode";
      globalStatusText.style.color = "var(--color-primary)";
    }
  }

  function updateDiagnosticsUI() {
    // Render Torch state
    if (hardwareDiagnostics.torch_available) {
      diagTorch.innerHTML = `<span class="badge-success">Loaded</span>`;
    } else {
      diagTorch.innerHTML = `<span class="badge-warning">Not Found</span>`;
    }

    // Render CUDA state
    const cudaErrorRow = document.getElementById("cuda-error-row");
    const cudaErrorMsg = document.getElementById("cuda-error-msg");
    if (hardwareDiagnostics.cuda_available) {
      diagCuda.innerHTML = `<span class="badge-success">CUDA Active</span>`;
      gpuDetectRow.style.display = "flex";
      gpuDetectedName.textContent = hardwareDiagnostics.gpu_name || "NVIDIA Graphics Device";
      if (cudaErrorRow) cudaErrorRow.style.display = "none";
    } else {
      if (hardwareDiagnostics.gpu_name) {
        diagCuda.innerHTML = `<span class="badge-warning">GPU Inactive</span>`;
        gpuDetectRow.style.display = "flex";
        let gpuLabel = hardwareDiagnostics.gpu_name;
        if (hardwareDiagnostics.vram_total_gb) {
          gpuLabel += ` (${hardwareDiagnostics.vram_total_gb} GB)`;
        }
        gpuDetectedName.textContent = `${gpuLabel} (Not Activated)`;
      } else {
        diagCuda.innerHTML = `<span class="badge-warning">Unavailable</span>`;
        gpuDetectRow.style.display = "none";
      }
      
      if (hardwareDiagnostics.cuda_error) {
        if (cudaErrorRow && cudaErrorMsg) {
          cudaErrorRow.style.display = "block";
          cudaErrorMsg.textContent = hardwareDiagnostics.cuda_error;
        }
      } else {
        if (cudaErrorRow) cudaErrorRow.style.display = "none";
      }
    }

    // Render Docling state
    if (hardwareDiagnostics.docling_available) {
      diagDocling.innerHTML = `<span class="badge-success">Installed</span>`;
    } else {
      diagDocling.innerHTML = `<span class="badge-info">Simulation (Lite)</span>`;
    }
    
    lucide.createIcons();
  }

  // --- File Selection Handlers ---
  const btnSelectDocs = document.getElementById("btn-select-docs");
  if (btnSelectDocs) {
    btnSelectDocs.addEventListener("click", async () => {
      try {
        const response = await fetch("/api/select-input-files");
        const data = await response.json();
        if (data.success && data.paths && data.paths.length > 0) {
          data.paths.forEach(path => {
            if (!pendingFiles.includes(path)) {
              pendingFiles.push(path);
            }
          });
          updatePendingFilesUI();
        }
      } catch (err) {
        showToast("Failed to open file selector", "danger", "alert-circle");
      }
    });
  }

  function updatePendingFilesUI() {
    if (pendingFiles.length > 0) {
      pendingFilesContainer.style.display = "block";
      pendingFilesList.innerHTML = pendingFiles.map(p => {
        const name = p.split(/[\\/]/).pop();
        return `<li style="padding: 0.25rem 0; border-bottom: 1px solid var(--border-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;" title="${name}">${name}</li>`;
      }).join("");
    } else {
      pendingFilesContainer.style.display = "none";
    }
  }

  if (btnStartConversion) {
    btnStartConversion.addEventListener("click", async () => {
      if (pendingFiles.length === 0) return;
      
      const filesToProcess = [...pendingFiles];
      pendingFiles = [];
      updatePendingFilesUI();
      
      for (const path of filesToProcess) {
        await processLocalFile(path);
      }
    });
  }
  
  // --- Async Processing ---
  function processLocalFile(filePath) {
    return new Promise((resolve) => {
      // Trigger loading screen
      setViewerLoading(true, "Initializing Task...", "Connecting to parser backend");
      
      extractionTerminal.style.display = "block";
      terminalOutput.textContent = "";
      
      fetch("/api/process-local-file", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ file_path: filePath })
      })
      .then(response => response.json())
      .then(data => {
        if (data.success) {
          activeExtractionId = data.task_id;
          if (cancelExtractionBtn) {
              cancelExtractionBtn.style.display = "inline-flex";
              cancelExtractionBtn.disabled = false;
              cancelExtractionBtn.innerHTML = `<i data-lucide="x-circle" style="width: 14px; height: 14px; margin-right: 4px; vertical-align: middle;"></i> Cancelar`;
              lucide.createIcons();
          }
          pollStatus(data.task_id, data.filename, resolve);
        } else {
          setViewerLoading(false);
          showToast(data.error || "Failed to initiate parsing task", "danger", "alert-triangle");
          resolve();
        }
      })
      .catch(err => {
        setViewerLoading(false);
        showToast("Failed to connect to the backend server", "danger", "wifi-off");
        resolve();
      });
    });
  }

  function setViewerLoading(isLoading, msg = "", step = "") {
    if (isLoading) {
      viewerActions.style.display = "none";
    }
  }

  function pollStatus(taskId, filename, onComplete) {
    let attempts = 0;
    const interval = setInterval(async () => {
      attempts++;
      try {
        const response = await fetch(`/api/status/${taskId}`);
        const data = await response.json();

        if (data.success) {
          const task = data.task;
          
          if (task.logs) {
            terminalOutput.textContent = task.logs.join('\n');
            extractionTerminal.scrollTop = extractionTerminal.scrollHeight;
          }
          
          if (task.status === "completed") {
            clearInterval(interval);
            setViewerLoading(false);
            if (cancelExtractionBtn) cancelExtractionBtn.style.display = "none";
            
            // Add to session store
            const newExtraction = {
              id: taskId,
              filename: filename,
              text: task.result.text,
              device: task.result.device_used,
              warning: task.result.warning,
              saved_path: task.result.saved_path,
              timestamp: new Date().toLocaleTimeString()
            };
            
            recentExtractions.unshift(newExtraction);
            activeExtractionId = taskId;
            
            updateHistoryUI();
            renderDocument(newExtraction);
            showToast("Document layout extracted successfully!", "success", "check-circle");
            if (onComplete) onComplete();
          } 
          else if (task.status === "failed") {
            clearInterval(interval);
            setViewerLoading(false);
            if (cancelExtractionBtn) cancelExtractionBtn.style.display = "none";
            showToast(task.error || "Parser task failed.", "danger", "alert-triangle");
            renderErrorState(task.error || "Unknown extraction pipeline failure.");
            if (onComplete) onComplete();
          }
        } else {
          clearInterval(interval);
          setViewerLoading(false);
          if (cancelExtractionBtn) cancelExtractionBtn.style.display = "none";
          showToast("Task tracking session lost.", "danger", "alert-octagon");
          if (onComplete) onComplete();
        }
      } catch (err) {
        // Tolerates brief connection drops, stops after 5 consecutive failures
        if (attempts > 50) {
          clearInterval(interval);
          setViewerLoading(false);
          if (cancelExtractionBtn) cancelExtractionBtn.style.display = "none";
          showToast("Failed to contact task monitor.", "danger", "wifi-off");
          if (onComplete) onComplete();
        }
      }
    }, 1000);
  }
  
  // --- Cancel Extraction Logic ---
  if (cancelExtractionBtn) {
    cancelExtractionBtn.addEventListener("click", async () => {
      if (!activeExtractionId) return;
      
      cancelExtractionBtn.disabled = true;
      cancelExtractionBtn.innerHTML = `<i data-lucide="loader" style="width: 14px; height: 14px; margin-right: 4px; vertical-align: middle;" class="spin"></i> Cancelando...`;
      lucide.createIcons();
      
      try {
        const response = await fetch(`/api/cancel/${activeExtractionId}`, { method: "POST" });
        const data = await response.json();
        if (data.success) {
          showToast("Sinal de cancelamento enviado.", "info", "info");
        } else {
          showToast(data.error || "Erro ao cancelar", "danger", "alert-circle");
          cancelExtractionBtn.disabled = false;
          cancelExtractionBtn.innerHTML = `<i data-lucide="x-circle" style="width: 14px; height: 14px; margin-right: 4px; vertical-align: middle;"></i> Cancelar`;
          lucide.createIcons();
        }
      } catch (e) {
        showToast("Erro de conexão", "danger", "wifi-off");
        cancelExtractionBtn.disabled = false;
        cancelExtractionBtn.innerHTML = `<i data-lucide="x-circle" style="width: 14px; height: 14px; margin-right: 4px; vertical-align: middle;"></i> Cancelar`;
        lucide.createIcons();
      }
    });
  }

  // --- Render Layout Data in Viewer ---
  function renderDocument(doc) {
    viewerDocTitle.textContent = doc.filename;
    viewerDocMeta.textContent = `Processed via ${doc.device.toUpperCase()} at ${doc.timestamp}`;
    
    // Add warning banner if one is present
    let warningBanner = "";
    if (doc.warning) {
      warningBanner = `
        <blockquote class="warning">
          <strong>Pipeline Notification:</strong><br>
          ${doc.warning}
        </blockquote>
      `;
    }

    markdownRenderer.innerHTML = warningBanner + `
      <div class="empty-state">
        <i data-lucide="check-circle" style="width: 48px; height: 48px; stroke-width: 1.5; color: var(--color-success); margin-bottom: 1rem; display: block; margin-left: auto; margin-right: auto;"></i>
        <p>Extração finalizada com sucesso! O arquivo Markdown foi salvo.</p>
        <p style="font-size: 0.85rem; color: var(--text-muted); margin-top: 0.5rem;">Caminho: <strong>${doc.saved_path || "Pasta de origem"}</strong></p>
      </div>
    `;
    viewerActions.style.display = "none"; // Hide copy/download actions
    lucide.createIcons();
  }

  function renderErrorState(errText) {
    viewerDocTitle.textContent = "Extraction Failed";
    viewerDocMeta.textContent = "Error log";
    viewerActions.style.display = "none";
    
    markdownRenderer.innerHTML = `
      <div style="color: var(--color-danger); padding: 1rem; border: 1px solid rgba(239, 68, 68, 0.2); border-radius: var(--radius-sm); background: rgba(239, 68, 68, 0.05);">
        <h3><i data-lucide="alert-triangle" style="vertical-align: middle; margin-right: 0.5rem;"></i> pipeline_failure_error</h3>
        <p style="margin-top: 0.5rem; font-family: var(--font-mono); font-size: 0.85rem;">${errText}</p>
      </div>
    `;
    lucide.createIcons();
  }

  // --- Smart Client-Side Markdown Parser ---
  function parseMarkdown(md) {
    if (!md) return "";
    
    let html = md;
    
    // Escape HTML characters to prevent XSS issues
    html = html
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");

    // Code blocks
    html = html.replace(/```([\s\S]*?)```/g, (match, code) => {
      return `<pre><code>${code.trim()}</code></pre>`;
    });

    // Inline code
    html = html.replace(/`([^`\n]+)`/g, "<code>$1</code>");

    // Headers
    html = html.replace(/^# (.*$)/gim, "<h1>$1</h1>");
    html = html.replace(/^## (.*$)/gim, "<h2>$1</h2>");
    html = html.replace(/^### (.*$)/gim, "<h3>$1</h3>");

    // Blockquotes
    html = html.replace(/^\&gt;\s*\[\!WARNING\](.*$)/gim, '<blockquote class="warning"><strong>Warning</strong>');
    html = html.replace(/^\&gt;\s*\[\!IMPORTANT\](.*$)/gim, '<blockquote class="warning"><strong>Important</strong>');
    html = html.replace(/^\&gt;\s*\[\!NOTE\](.*$)/gim, '<blockquote><strong>Note</strong>');
    html = html.replace(/^\&gt;\s*(.*$)/gim, "<blockquote>$1</blockquote>");
    
    // Combine sequential blockquotes safely
    html = html.replace(/<\/blockquote>\s*<blockquote>/g, "<br>");

    // Unordered lists
    html = html.replace(/^\s*-\s+(.*$)/gim, "<li>$1</li>");
    // Wrap lists in ul
    html = html.replace(/(<li>[\s\S]*?<\/li>)/g, "<ul>$1</ul>");
    html = html.replace(/<\/ul>\s*<ul>/g, "");

    // Bold text
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");

    // Linebreaks
    html = html.replace(/\n\n/g, "<p></p>");
    html = html.replace(/\n/g, "<br>");

    return html;
  }

  // --- Recent Extraction Sidebar ---
  function updateHistoryUI() {
    if (recentExtractions.length === 0) {
      historyEmpty.style.display = "block";
      return;
    }
    historyEmpty.style.display = "none";
    
    // Map items to nodes
    historyContainer.innerHTML = recentExtractions.map(doc => {
      const isSelected = doc.id === activeExtractionId ? "active" : "";
      const devClass = doc.device === "cuda" || doc.device === "gpu" ? "device-cuda" : "device-cpu";
      const devLabel = doc.device.toUpperCase() === "CUDA" ? "GPU" : doc.device.toUpperCase();
      
      return `
        <div class="history-item ${isSelected}" data-id="${doc.id}">
          <div class="history-info">
            <span class="history-name">${doc.filename}</span>
            <div class="history-meta">
              <span>${doc.timestamp}</span>
              <span class="history-device-tag ${devClass}">${devLabel}</span>
            </div>
          </div>
        </div>
      `;
    }).join("");

    // Setup history click listeners
    const items = historyContainer.querySelectorAll(".history-item");
    items.forEach(item => {
      item.addEventListener("click", () => {
        const docId = item.getAttribute("data-id");
        activeExtractionId = docId;
        
        // Highlight active sidebar item
        items.forEach(i => i.classList.remove("active"));
        item.classList.add("active");
        
        // Load in viewer
        const selectedDoc = recentExtractions.find(d => d.id === docId);
        if (selectedDoc) {
          renderDocument(selectedDoc);
        }
      });
    });
  }

  // --- Copy & Download Actions ---
  copyBtn.addEventListener("click", () => {
    const activeDoc = recentExtractions.find(d => d.id === activeExtractionId);
    if (!activeDoc) return;

    navigator.clipboard.writeText(activeDoc.text)
      .then(() => {
        showToast("Markdown text copied to clipboard!", "success", "clipboard-check");
      })
      .catch(() => {
        showToast("Failed to copy text.", "danger", "alert-circle");
      });
  });

  downloadBtn.addEventListener("click", () => {
    const activeDoc = recentExtractions.find(d => d.id === activeExtractionId);
    if (!activeDoc) return;

    const blob = new Blob([activeDoc.text], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    
    // Clean original filename and append md extension
    const baseName = activeDoc.filename.replace(/\.[^/.]+$/, "");
    link.href = url;
    link.download = `${baseName}_extracted.md`;
    document.body.appendChild(link);
    link.click();
    
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
    showToast("Downloaded markdown file!", "success", "file-down");
  });

  // --- Custom Toast Alert Notification ---
  let toastTimeout;
  function showToast(message, type = "success", iconName = "info") {
    clearTimeout(toastTimeout);
    
    toastText.textContent = message;
    toast.className = `toast active ${type}`;
    
    // Set custom icon
    toastIcon.setAttribute("data-lucide", iconName);
    lucide.createIcons();

    toastTimeout = setTimeout(() => {
      toast.classList.remove("active");
    }, 4000);
  }
});
