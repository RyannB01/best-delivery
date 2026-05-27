const API = "http://localhost:8000";
let currentArea = "";
let currentPincode = "";
let selectedCategory = "";

const LABELS = {
    delivery_time: "Delivery Speed",
    rating: "Restaurant Rating",
    delivery_fee: "Delivery Fee",
    offers: "Active Offers",
    distance: "Distance",
    app_encoded: "App Brand",
    time_encoded: "Time of Day",
};

// Category chip selection
document.getElementById("categoryChips").addEventListener("click", e => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    document.querySelectorAll(".chip").forEach(c => c.classList.remove("active"));
    chip.classList.add("active");
    selectedCategory = chip.dataset.category;

    // Auto re-rank if results are already showing
    const results = document.getElementById("results");
    if (!results.classList.contains("hidden")) {
        fetchRankings();
    }
});

function show(id) { document.getElementById(id).classList.remove("hidden"); }
function hide(id) { document.getElementById(id).classList.add("hidden"); }

function showError(msg) {
    const el = document.getElementById("error");
    el.textContent = msg;
    show("error");
}
function clearError() { hide("error"); }

function setLoading(on, msg = "Fetching live rankings...") {
    document.getElementById("loadingText").textContent = msg;
    on ? show("loading") : hide("loading");
}

// Format stats in a user-friendly way
function formatDelivery(mins) {
    if (!mins || mins === 0) return "Unknown";
    return `${Math.round(mins)} min`;
}

function formatRating(rating) {
    if (!rating || rating === 0) return "No rating";
    const stars = Math.round(rating * 2) / 2; // round to nearest 0.5
    return `${stars} ★`;
}

function formatFee(fee) {
    // Delivery fee from listing APIs is often 0 because it's calculated at checkout
    // Show "Fee varies" instead of "Free delivery" to avoid misleading users
    return "Fee varies";
}

function formatOffers(offers) {
    if (!offers || offers === 0) return null;
    return "Offers available";
}

function statClass(type, value) {
    if (type === "time" && value <= 25) return "good";
    if (type === "time" && value >= 45) return "warn";
    if (type === "fee" && value === 0) return "good";
    if (type === "rating" && value >= 4.3) return "good";
    return "";
}

async function fetchRankings() {
    const area = document.getElementById("areaInput").value.trim();
    const pincode = document.getElementById("pincodeInput").value.trim();

    if (!area && !pincode) {
        showError("Enter an area name or pincode.");
        return;
    }

    currentArea = area;
    currentPincode = pincode;
    clearError();
    hide("results");
    hide("explainSection");
    hide("explainBox");
    setLoading(true);

    try {
        const params = new URLSearchParams();
        if (area) params.set("area", area);
        if (pincode) params.set("pincode", pincode);
        if (selectedCategory) params.set("category", selectedCategory);

        const res = await fetch(`${API}/rank?${params}`);

        if (res.status === 404) {
            // Not in DB — trigger on-demand scrape
            setLoading(true, "New area detected — scraping live data (this takes ~2 minutes)...");
            const refreshRes = await fetch(
                `${API}/refresh?area=${encodeURIComponent(area || "")}&pincode=${encodeURIComponent(pincode || "")}`,
                { method: "POST" }
            );
            if (!refreshRes.ok) {
                const errData = await refreshRes.json().catch(() => ({}));
                throw new Error(errData.detail || "Could not scrape data for this area.");
            }

            // Retry — backend now does fuzzy area matching so this should work
            setLoading(true, "Done — ranking now...");
            const retryRes = await fetch(`${API}/rank?${params}`);
            if (!retryRes.ok) {
                // Last resort: try area-only
                if (area) {
                    const areaParams = new URLSearchParams();
                    areaParams.set("area", area);
                    if (selectedCategory) areaParams.set("category", selectedCategory);
                    const areaRes = await fetch(`${API}/rank?${areaParams}`);
                    if (areaRes.ok) {
                        const data = await areaRes.json();
                        renderCards(data);
                        show("results");
                        show("explainSection");
                        setLoading(false);
                        return;
                    }
                }
                throw new Error("No data found for this area. The scraper may not cover this pincode yet.");
            }
            const data = await retryRes.json();
            renderCards(data);
        } else if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || `Server error ${res.status}`);
        } else {
            const data = await res.json();
            renderCards(data);
        }

        show("results");
        show("explainSection");
    } catch (err) {
        showError(`${err.message}`);
    } finally {
        setLoading(false);
    }
}

function renderCards(data) {
    const label = selectedCategory ? ` for "${selectedCategory}"` : "";
    document.getElementById("resultsTitle").textContent =
        `Best app in "${data.area}"${label} — updated ${new Date().toLocaleTimeString()}`;

    const container = document.getElementById("cards");
    container.innerHTML = "";

    data.rankings.forEach(item => {
        const card = document.createElement("div");
        card.className = `app-card rank-${item.rank}`;

        const timeClass = statClass("time", item.avg_delivery_time_min);
        const feeClass = statClass("fee", item.avg_delivery_fee);
        const ratingClass = statClass("rating", item.avg_rating);
        const offersText = formatOffers(item.avg_active_offers);

        card.innerHTML = `
            <div class="rank-num">#${item.rank}</div>
            <div class="app-info">
                <div class="app-name">${item.app}</div>
                <div class="app-stats">
                    <span class="stat ${timeClass}">${formatDelivery(item.avg_delivery_time_min)}</span>
                    <span class="stat ${ratingClass}">${formatRating(item.avg_rating)}</span>
                    <span class="stat ${feeClass}">${formatFee(item.avg_delivery_fee)}</span>
                    ${offersText ? `<span class="stat good">${offersText}</span>` : ""}
                </div>
                <div class="feedback-row">
                    <button class="feedback-btn" onclick="sendFeedback('${item.feedback_id}', true, this)">Helpful</button>
                    <button class="feedback-btn" onclick="sendFeedback('${item.feedback_id}', false, this)">Not helpful</button>
                </div>
            </div>
            <div class="score-pill">
                ${item.score}
                <span class="score-label">score</span>
            </div>
        `;
        container.appendChild(card);
    });
}

async function sendFeedback(feedbackId, helpful, btn) {
    const row = btn.closest(".feedback-row");
    row.querySelectorAll(".feedback-btn").forEach(b => b.disabled = true);
    btn.classList.add("voted");
    btn.textContent = helpful ? "Thanks!" : "Noted";
    try {
        await fetch(
            `${API}/feedback?feedback_id=${encodeURIComponent(feedbackId)}&helpful=${helpful}`,
            { method: "POST" }
        );
    } catch { /* best-effort */ }
}

async function toggleExplanation() {
    const box = document.getElementById("explainBox");
    if (!box.classList.contains("hidden")) { hide("explainBox"); return; }
    try {
        const res = await fetch(`${API}/explain`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        renderExplanation(data);
        show("explainBox");
    } catch (err) {
        // Show error inline next to the button instead of the main error box
        const btn = document.querySelector(".explain-btn");
        btn.textContent = `Error: ${err.message}`;
        setTimeout(() => { btn.textContent = "Why this ranking?"; }, 3000);
    }
}

function renderExplanation(data) {
    const box = document.getElementById("explainBox");
    if (!data.model_trained) {
        box.innerHTML = `
            <p style="font-weight:600;margin-bottom:0.5rem">How rankings work</p>
            <p style="font-size:0.9rem;color:#555;margin-bottom:1rem">
                The model scores each app based on these factors:
            </p>
            ${Object.entries(data.formula_weights || {}).map(([k, v]) => `
                <div class="factor-bar">
                    <span class="factor-label">${LABELS[k] || k}</span>
                    <div class="bar-track"><div class="bar-fill" style="width:${parseInt(v)}%"></div></div>
                    <span class="factor-value">${v}</span>
                </div>`).join("")}
        `;
        return;
    }

    const importances = data.feature_importances;
    if (!importances) {
        box.innerHTML = "<p>No explanation available yet.</p>";
        return;
    }

    const sorted = Object.entries(importances).sort((a, b) => b[1] - a[1]);
    let html = `
        <p style="font-weight:600;margin-bottom:0.5rem">How rankings work</p>
        <p style="font-size:0.9rem;color:#555;margin-bottom:1rem">
            Top factor: <strong>${LABELS[data.top_factor] || data.top_factor}</strong>
        </p>
    `;
    sorted.forEach(([key, val]) => {
        const pct = Math.round(val * 100);
        html += `
            <div class="factor-bar">
                <span class="factor-label">${LABELS[key] || key}</span>
                <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
                <span class="factor-value">${pct}%</span>
            </div>`;
    });
    box.innerHTML = html;
}

function useMyLocation() {
    if (!navigator.geolocation) { showError("Geolocation not supported."); return; }
    const btn = document.getElementById("locationBtn");
    btn.textContent = "Detecting...";
    btn.disabled = true;
    navigator.geolocation.getCurrentPosition(
        async pos => {
            try {
                const { latitude, longitude } = pos.coords;
                const res = await fetch(
                    `https://nominatim.openstreetmap.org/reverse?lat=${latitude}&lon=${longitude}&format=json`
                );
                const geo = await res.json();
                const area = geo.address?.suburb || geo.address?.neighbourhood ||
                             geo.address?.city_district || geo.address?.city || "";
                const pincode = geo.address?.postcode || "";
                document.getElementById("areaInput").value = area;
                document.getElementById("pincodeInput").value = pincode;
                fetchRankings();
            } catch {
                showError("Could not determine your area.");
            } finally {
                btn.textContent = "Use My Location";
                btn.disabled = false;
            }
        },
        err => {
            showError(`Location error: ${err.message}`);
            btn.textContent = "Use My Location";
            btn.disabled = false;
        }
    );
}

document.getElementById("areaInput").addEventListener("keydown", e => { if (e.key === "Enter") fetchRankings(); });
document.getElementById("pincodeInput").addEventListener("keydown", e => { if (e.key === "Enter") fetchRankings(); });
