/* Full address for citizens, Google Maps links for officers. */
document.addEventListener("DOMContentLoaded", () => {
  const PIN = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" style="vertical-align:-4px;margin-right:4px"><path fill="#ea4335" d="M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7z"/><circle cx="12" cy="9" r="2.6" fill="#fff"/></svg>';
  const svg = d => `<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" style="vertical-align:-4px;margin-right:6px" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
  const SHARE = svg('<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.6 10.5l6.8-4M8.6 13.5l6.8 4"/>');
  const mapsUrl = q => "https://www.google.com/maps/search/?api=1&query=" + encodeURIComponent(q);
  const link = (url, text) => {
    const a = document.createElement("a");
    a.href = url; a.target = "_blank"; a.rel = "noopener"; a.textContent = text;
    a.insertAdjacentHTML("afterbegin", PIN);
    a.title = "Open in Google Maps";
    a.onclick = e => e.stopPropagation();  // don't also open the complaint
    return a;
  };
  const form = document.getElementById("cf");

  if (form) {  // ----- citizen page -----
    const box = document.createElement("fieldset");
    box.style.cssText = "border:0;padding:0;margin:0";
    const field = (id, label, extra = "") => `<label>${label}<input type="text" id="${id}" maxlength="${id === "aPin" ? 6 : 60}" ${extra}></label>`;
    box.innerHTML = `<p class="small muted">Tap the map or "Use my location" to fill the address, then check it.</p>
      <div class="row">${field("aRoad", "Road / street")}${field("aCircle", "Circle / landmark")}</div>
      <div class="row">${field("aArea", "Area")}${field("aCity", "City", 'value="Bengaluru"')}${field("aPin", "Pincode", 'inputmode="numeric"')}</div>
      <p class="small" id="aMap"></p><p class="small muted">Address lookup © OpenStreetMap contributors</p>`;
    document.getElementById("gps").insertAdjacentHTML("afterbegin", PIN);
    document.getElementById("loc").before(box);
    const val = id => document.getElementById(id).value.trim();
    const set = (id, v) => { document.getElementById(id).value = v || ""; };

    let last = "";
    setInterval(async () => {  // `pick` is the map spot chosen on this page
      if (typeof pick === "undefined" || !pick) { if (last) { last = ""; document.getElementById("aMap").textContent = ""; } return; }
      const lat = pick.lat, lng = pick.lng, key = lat + "," + lng;
      if (key === last) return;
      last = key;
      document.getElementById("aMap").replaceChildren(link(mapsUrl(key), "Check this spot on Google Maps"));
      ["aRoad", "aCircle", "aArea", "aPin"].forEach(id => set(id, ""));
      try {
        const r = await fetch(`https://nominatim.openstreetmap.org/reverse?format=jsonv2&accept-language=en&lat=${lat}&lon=${lng}`);
        if (!r.ok) throw new Error();
        const a = (await r.json()).address || {};
        if (key !== last) return;  // a newer spot was picked meanwhile
        set("aRoad", a.road);
        set("aCircle", a.amenity || a.junction || a.neighbourhood);
        set("aArea", a.suburb || a.neighbourhood || a.city_district);
        set("aCity", a.city || a.town || "Bengaluru");
        set("aPin", (a.postcode || "").replace(/\s/g, ""));
      } catch (_) { say($("#msg"), "Could not look up the address. Please type it.", "err"); }
    }, 1000);

    // Runs before the page's own submit handler, which sends the #loc value.
    document.addEventListener("submit", e => {
      if (e.target !== form) return;
      if (!(val("aRoad") || val("aCircle")) || !val("aArea") || !/^\d{6}$/.test(val("aPin"))) {
        e.preventDefault(); e.stopPropagation();
        return say($("#msg"), "Enter the road or landmark, the area and a 6-digit pincode.", "err");
      }
      const city = val("aCity") || "Bengaluru";
      document.getElementById("loc").value = [val("aRoad"), val("aCircle"), val("aArea"), city + " - " + val("aPin")].filter(Boolean).join(", ").slice(0, 250);
    }, true);
    return;
  }

  // ----- ward officer and city admin pages -----
  let cache = new Map(), loading = null;
  const load = () => loading || (loading = api("/api/complaints").then(rows => { cache = new Map(rows.map(c => [c.public_id, c])); }).finally(() => { loading = null; }));
  const urlFor = c => mapsUrl(c.lat != null && c.lng != null ? c.lat + "," + c.lng : [c.location_text, c.ward_name, "Bengaluru"].filter(Boolean).join(", "));

  function addShare(div, c, url) {
    const english = (document.getElementById("drawer").textContent.match(/In English:\s*([\s\S]+?)\s*Category:/) || [])[1];
    const d = (english || c.description).trim().replace(/\s+/g, " ");
    const summary = d.length > 200 ? d.slice(0, 200).replace(/\s\S*$/, "") + "..." : d;
    const message = [
      "Hello,", "",
      `Please look into this ${c.priority.toLowerCase()} priority complaint (${c.public_id}) about ${c.category} in ${c.ward_name} ward.`, "",
      "Problem: " + summary,
      "Address: " + [c.location_text, c.ward_name + " ward (" + c.ward_id + ")"].filter(Boolean).join(", "),
      "Location: " + url, "", "Thank you."
    ].filter((line, i, all) => line || all[i - 1]).join("\n");

    const btn = text => { const b = document.createElement("button"); b.type = "button"; b.className = "btn sm"; b.textContent = text; return b; };
    const share = btn("Share"), copy = btn("Copy message");
    const row = document.createElement("div");
    row.className = "row"; row.style.marginTop = "8px";
    row.append(share);
    div.append(row);
    let file = null;  // fetched in advance: sharing must start straight from the tap
    const ready = !c.has_photo ? Promise.resolve() :
      fetch(`/api/complaints/${encodeURIComponent(c.public_id)}/photo`)
        .then(r => r.ok ? r.blob() : null)
        .then(b => { if (b) file = new File([b], `${c.public_id}.${b.type.split("/")[1] || "jpg"}`, { type: b.type }); })
        .catch(() => {});
    const download = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(file); a.download = file.name; a.click(); };
    share.disabled = true; share.textContent = "Preparing...";
    ready.finally(() => { share.disabled = false; share.innerHTML = SHARE + "Share"; });

    copy.onclick = async () => { try { await navigator.clipboard.writeText(message); toast("Message copied"); return true; } catch (_) { window.prompt("Copy this message:", message); return false; } };
    share.onclick = async () => {
      const data = { text: message };
      if (file && navigator.canShare && navigator.canShare({ files: [file] })) data.files = [file];
      if (navigator.share) {
        try { await navigator.share(data); if (file && !data.files) toast("This device could not attach the photo"); return; }
        catch (e) { if (e.name === "AbortError") return; }
      }
      if (file) download();
      if (await copy.onclick()) toast(file ? "Photo downloaded and message copied: paste and attach in any app" : "Message copied: paste it in any app");
    };
  }

  async function decorate() {
    const rows = [...document.querySelectorAll("tr[data-id]:not([data-map])")];
    const dr = document.getElementById("drawer");
    const id = dr && !dr.hidden && !dr.querySelector(".mapbox") && (dr.textContent.match(/GS-[A-Z0-9]+/) || [])[0];
    if (!rows.length && !id) return;
    rows.forEach(r => r.setAttribute("data-map", ""));
    if (rows.some(r => !cache.has(r.dataset.id)) || id) await load();
    rows.forEach(r => { const c = cache.get(r.dataset.id); if (c) r.cells[0].append(" ", link(urlFor(c), "")); });
    const c = id && cache.get(id);
    if (c && !dr.querySelector(".mapbox")) {
      const div = document.createElement("div");
      div.className = "mapbox callout info";
      const head = document.createElement("h3");
      head.textContent = "Full address";
      div.append(head);
      [["Address", c.location_text || "Not given by citizen"], ["Ward", `${c.ward_name} (${c.ward_id})`], ["City", "Bengaluru"]].forEach(([k, v]) => {
        const p = document.createElement("p"), key = document.createElement("b");
        p.style.margin = "4px 0"; key.textContent = k + ": "; p.append(key, v); div.append(p);
      });
      div.append(link(urlFor(c), c.lat != null ? "Open exact spot in Google Maps" : "Search address in Google Maps"));
      const tl = dr.querySelector(".timeline");
      ((tl && tl.previousElementSibling) || dr.lastElementChild).before(div);
      addShare(div, c, urlFor(c));
    }
  }
  new MutationObserver(() => decorate().catch(() => {})).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden"] });
});