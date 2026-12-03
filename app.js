(function () {
  "use strict";

  var root = document.documentElement;
  var selected = "全部";
  var query = "";
  var allNews = [];
  var partyData = [];
  var plaPayload = null;
  var visitsPayload = null;
  var cyberPayload = null;
  var factcheckPayload = null;
  var partyLoaded = false;
  var partyContactFilter = "";
  var rankingPayload = null;
  var rankingFilter = "全部";
  var lastUpdatedAt = "";
  var lastCheckAt = 0;
  var refreshInFlight = false;
  var visibleLimit = 18;
  var pageSize = 18;
  var fallbackImage = "assets/news-placeholder.svg?v=20261202-2";
  var parties = [
    { key: "中國國民黨", label: "中國國民黨", color: "var(--blue)" },
    { key: "台灣民眾黨", label: "台灣民眾黨", color: "var(--teal)" },
    { key: "民主進步黨", label: "民主進步黨", color: "var(--green)" },
    { key: "無黨籍／地方團體／未能判定", label: "無黨籍／地方團體／未能判定", color: "var(--gray)" }
  ];

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }
  function safeUrl(value) {
    if (!value) return "";
    try {
      var url = new URL(value, location.href);
      return /^https?:$/.test(url.protocol) ? url.href : "";
    } catch (error) { return ""; }
  }
  function fmt(value, dateOnly) {
    var date = new Date(value);
    if (isNaN(date.getTime())) return "時間未提供";
    var options = dateOnly
      ? { timeZone: "Asia/Taipei", year: "numeric", month: "2-digit", day: "2-digit" }
      : { timeZone: "Asia/Taipei", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" };
    var parts = new Intl.DateTimeFormat("zh-TW", options).formatToParts(date);
    var values = {};
    parts.forEach(function (part) { values[part.type] = part.value; });
    return dateOnly ? values.year + "/" + values.month + "/" + values.day : values.year + "/" + values.month + "/" + values.day + " " + values.hour + ":" + values.minute;
  }
  function taipeiParts(date) {
    var parts = new Intl.DateTimeFormat("en-US", { timeZone: "Asia/Taipei", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(date);
    var values = {};
    parts.forEach(function (part) { values[part.type] = part.value; });
    return values;
  }
  function taipeiDayKey(date) {
    var parts = taipeiParts(date);
    return parts.year + "-" + parts.month + "-" + parts.day;
  }
  function normalize(item) {
    return {
      category: item.category || "", title: item.title || "", summary: item.summary || "", url: item.url || "",
      source: item.source || "", published_at: item.published_at || "", thumbnail_url: item.thumbnail_url && item.thumbnail_url.indexOf("placehold.co") >= 0 ? fallbackImage : (item.thumbnail_url || ""),
      media_type: item.media_type || "news", party_tags: item.party_tags || [], party_tag: item.party_tag || "",
      itinerary_tag: item.itinerary_tag || "", risk_type: item.risk_type || "", indicators: item.indicators || {},
      activity_areas: item.activity_areas || [], response_summary: item.response_summary || ""
    };
  }
  function normalizedText(value) {
    return String(value || "").toLocaleLowerCase().replace(/https?:\/\/\S+/g, "")
      .replace(/中央社|公視新聞網|自由時報|聯合報|中時新聞網|新頭殼|風傳媒|報導者|鏡新聞|華視新聞/g, "")
      .replace(/[^\u3400-\u9fff\uF900-\uFAFFa-z0-9]/g, "");
  }
  function similarity(a, b) {
    var left = normalizedText(a);
    var right = normalizedText(b);
    if (!left || !right) return 0;
    if (left === right || left.indexOf(right) >= 0 || right.indexOf(left) >= 0) return Math.min(left.length, right.length) / Math.max(left.length, right.length);
    if (left.length < 4 || right.length < 4) return 0;
    var gramsA = {};
    var gramsB = {};
    var countA = 0;
    var countB = 0;
    var i;
    for (i = 0; i < left.length - 1; i += 1) { var ga = left.slice(i, i + 2); if (!gramsA[ga]) { gramsA[ga] = 1; countA += 1; } }
    for (i = 0; i < right.length - 1; i += 1) { var gb = right.slice(i, i + 2); if (!gramsB[gb]) { gramsB[gb] = 1; countB += 1; } }
    var overlap = 0;
    Object.keys(gramsA).forEach(function (gram) { if (gramsB[gram]) overlap += 1; });
    return (2 * overlap) / (countA + countB);
  }
  function uniqueItems(items) {
    var found = [];
    var urls = {};
    (items || []).forEach(function (raw) {
      var item = normalize(raw);
      var key = safeUrl(item.url);
      if (key && urls[key]) return;
      var duplicate = found.some(function (prior) { return similarity(item.title, prior.title) >= 0.68; });
      if (duplicate) return;
      if (key) urls[key] = true;
      found.push(item);
    });
    return found;
  }
  function redundantSummary(summary, title, source) {
    var text = String(summary || "").trim();
    if (!text) return true;
    var clean = normalizedText(text);
    var headline = normalizedText(title);
    var withSource = normalizedText(String(title || "") + String(source || ""));
    if (!clean || clean === headline || clean === withSource) return true;
    if (similarity(text, title) >= 0.74 || similarity(text, String(title || "") + String(source || "")) >= 0.68) return true;
    if (headline.indexOf(clean) >= 0 || clean.indexOf(headline) >= 0) return true;
    return false;
  }
  function appendSummary(parent, item, className) {
    if (!redundantSummary(item.summary, item.title, item.source)) parent.appendChild(el("p", className || "summary", item.summary));
  }
  function card(item) {
    var article = el("article", "card");
    article.dataset.category = item.category;
    article.dataset.url = safeUrl(item.url);
    article.dataset.search = (item.title + " " + item.source).toLocaleLowerCase();
    var badges = el("div", "badges");
    badges.appendChild(el("span", "media-tag", item.media_type === "video" ? "影音" : "新聞"));
    badges.appendChild(el("span", "tag category-tag", item.category));
    (item.party_tags || []).forEach(function (tag) { badges.appendChild(el("span", "tag party-tag", "#" + tag)); });
    if (item.party_tag && !(item.party_tags || []).length) badges.appendChild(el("span", "tag party-tag", item.party_tag));
    if (item.itinerary_tag) badges.appendChild(el("span", "tag itinerary-tag", item.itinerary_tag));
    if (item.risk_type) badges.appendChild(el("span", "tag risk-tag", item.risk_type));
    article.appendChild(badges);

    var imageBox = el("div", "imagebox");
    var image = el("img");
    image.src = safeUrl(item.thumbnail_url) || fallbackImage;
    image.alt = "";
    image.loading = "lazy";
    image.onerror = function () { image.onerror = null; image.src = fallbackImage; };
    imageBox.appendChild(image);
    if (item.media_type === "video") {
      var match = (item.url || "").match(/(?:v=|youtu\.be\/)([A-Za-z0-9_-]{11})/);
      if (match) {
        var play = el("button", "video-preview", "▶");
        play.type = "button";
        play.setAttribute("aria-label", "播放影音預覽");
        play.addEventListener("click", function () {
          var frame = document.createElement("iframe");
          frame.src = "https://www.youtube-nocookie.com/embed/" + match[1] + "?autoplay=1";
          frame.title = item.title;
          frame.allow = "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share";
          frame.allowFullscreen = true;
          frame.referrerPolicy = "strict-origin-when-cross-origin";
          imageBox.textContent = "";
          imageBox.appendChild(frame);
        });
        imageBox.appendChild(play);
      }
    }
    article.appendChild(imageBox);

    var body = el("div", "body");
    var heading = el("h3", "title");
    var titleLink = el("a", "", item.title);
    titleLink.href = safeUrl(item.url) || "#";
    titleLink.target = "_blank";
    titleLink.rel = "noopener noreferrer";
    heading.appendChild(titleLink);
    body.appendChild(heading);
    appendSummary(body, item, "summary");
    var footer = el("div", "foot");
    footer.appendChild(el("span", "", item.source || "來源未提供"));
    var time = el("time", "", fmt(item.published_at));
    time.dateTime = item.published_at || "";
    footer.appendChild(time);
    body.appendChild(footer);
    if (safeUrl(item.url)) {
      var read = el("a", "read", "閱讀原始報導 ↗");
      read.href = safeUrl(item.url);
      read.target = "_blank";
      read.rel = "noopener noreferrer";
      body.appendChild(read);
    }
    article.appendChild(body);
    return article;
  }
  function emptyMessage(message) {
    var wrap = el("div", "empty");
    wrap.appendChild(el("p", "", message));
    var clear = el("button", "small-button", "清除篩選條件");
    clear.type = "button";
    clear.addEventListener("click", function () {
      selected = "全部";
      query = "";
      var search = document.getElementById("search");
      if (search) search.value = "";
      applyFilter();
    });
    wrap.appendChild(clear);
    return wrap;
  }
  function renderGrid(id, items) {
    var section = document.getElementById(id);
    var grid = section && section.querySelector(".grid");
    if (!grid) return;
    var unique = uniqueItems(items);
    var playing = {};
    Array.prototype.forEach.call(grid.querySelectorAll(".card .imagebox iframe"), function (frame) {
      var cardNode = frame.closest(".card");
      if (cardNode && cardNode.dataset.url) playing[cardNode.dataset.url] = cardNode;
    });
    grid.textContent = "";
    if (!unique.length) {
      grid.appendChild(emptyMessage("找不到符合篩選條件的報導。"));
      Object.keys(playing).forEach(function (url) { grid.appendChild(playing[url]); });
      return;
    }
    unique.forEach(function (item) {
      var url = safeUrl(item.url);
      if (url && playing[url]) { grid.appendChild(playing[url]); delete playing[url]; }
      else grid.appendChild(card(item));
    });
    Object.keys(playing).forEach(function (url) { grid.appendChild(playing[url]); });
  }
  function updateFilterCounts() {
    var counts = { "全部": allNews.length };
    allNews.forEach(function (item) { counts[item.category] = (counts[item.category] || 0) + 1; });
    document.querySelectorAll(".filter").forEach(function (button) {
      var category = button.dataset.cat;
      if (!button.dataset.baseLabel) button.dataset.baseLabel = button.textContent.replace(/\s*\(\d+\)$/, "");
      button.textContent = button.dataset.baseLabel + " (" + (counts[category] || 0) + ")";
      button.setAttribute("aria-pressed", category === selected ? "true" : "false");
    });
  }
  function renderNews() {
    var section = document.getElementById("news-list");
    var grid = section && section.querySelector(".grid");
    if (!grid) return;
    var matched = allNews.filter(function (item) {
      return (selected === "全部" || item.category === selected) && (item.title + " " + item.source).toLocaleLowerCase().indexOf(query) >= 0;
    });
    var unique = uniqueItems(matched);
    var playing = {};
    Array.prototype.forEach.call(grid.querySelectorAll(".card .imagebox iframe"), function (frame) {
      var cardNode = frame.closest(".card");
      if (cardNode && cardNode.dataset.url) playing[cardNode.dataset.url] = cardNode;
    });
    grid.textContent = "";
    if (!unique.length) {
      grid.appendChild(emptyMessage(query ? "找不到符合關鍵字的報導。" : "找不到符合篩選條件的報導。"));
      Object.keys(playing).forEach(function (url) { grid.appendChild(playing[url]); });
    } else {
      unique.slice(0, visibleLimit).forEach(function (item) {
        var url = safeUrl(item.url);
        if (url && playing[url]) { grid.appendChild(playing[url]); delete playing[url]; }
        else grid.appendChild(card(item));
      });
    }
    Object.keys(playing).forEach(function (url) { grid.appendChild(playing[url]); });
    var more = document.getElementById("load-more");
    if (more) {
      var remaining = Math.max(0, unique.length - visibleLimit);
      more.hidden = remaining === 0;
      more.textContent = "載入更多（剩餘 " + remaining + " 筆）";
    }
    updateFilterCounts();
  }
  function renderBars(filter) {
    var chart = document.getElementById("party-chart");
    var list = document.getElementById("party-events");
    var heading = document.getElementById("party-events-title");
    if (!chart || !list) return;
    chart.textContent = "";
    var partyList = parties.slice().sort(function (a, b) {
      var aItem = partyData.find(function (entry) { return entry.party === a.key; });
      var bItem = partyData.find(function (entry) { return entry.party === b.key; });
      return (bItem ? bItem.count : 0) - (aItem ? aItem.count : 0);
    });
    var max = 1;
    partyList.forEach(function (party) {
      var item = partyData.find(function (entry) { return entry.party === party.key; });
      max = Math.max(max, item ? item.count : 0);
    });
    partyList.forEach(function (party) {
      var item = partyData.find(function (entry) { return entry.party === party.key; });
      var count = item ? item.count : 0;
      var row = el("button", "bar-row");
      row.type = "button";
      row.setAttribute("aria-pressed", filter === party.key ? "true" : "false");
      row.style.setProperty("--party-color", party.color);
      row.appendChild(el("span", "bar-name", party.label));
      var track = el("span", "bar-track");
      var fill = el("span", "bar-fill");
      fill.style.width = Math.max(count ? 3 : 0, 100 * count / max) + "%";
      track.appendChild(fill);
      row.appendChild(track);
      row.appendChild(el("span", "bar-count", count + " 則"));
      row.addEventListener("click", function () { partyContactFilter = party.key; renderBars(partyContactFilter); });
      chart.appendChild(row);
    });
    var events = [];
    partyData.forEach(function (item) { if (!filter || item.party === filter) events = events.concat(item.events || []); });
    events.sort(function (a, b) { return new Date(b.date || b.published_at) - new Date(a.date || a.published_at); });
    list.textContent = "";
    if (heading) heading.textContent = filter ? filter + "｜公開接觸事件" : "公開接觸事件";
    if (!events.length) { list.appendChild(el("p", "empty", "目前沒有符合條件的公開接觸報導。")); return; }
    events.forEach(function (event) {
      var itemCard = el("article", "event-item");
      itemCard.appendChild(el("div", "event-meta", fmt(event.date || event.published_at) + " · " + (event.source || "來源未提供") + " · " + (event.itinerary_tag || "接觸類型未標註")));
      itemCard.appendChild(el("h4", "", event.title || "未提供標題"));
      if (!redundantSummary(event.summary, event.title, event.source)) itemCard.appendChild(el("p", "", event.summary));
      var href = safeUrl(event.url);
      if (href) {
        var link = el("a", "", "查看原始報導 ↗");
        link.href = href; link.target = "_blank"; link.rel = "noopener noreferrer";
        itemCard.appendChild(link);
      }
      list.appendChild(itemCard);
    });
  }
  function applyFilter() { visibleLimit = pageSize; renderNews(); }
  function svgNode(name, attrs, text) {
    var node = document.createElementNS("http://www.w3.org/2000/svg", name);
    Object.keys(attrs || {}).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    if (text) node.textContent = text;
    return node;
  }
  function renderPlaTrend(rows, target) {
    target.textContent = "";
    var byDay = {};
    (rows || []).forEach(function (row) {
      var date = new Date(row.published_at);
      if (isNaN(date.getTime())) return;
      var key = taipeiDayKey(date);
      if (!byDay[key]) byDay[key] = row;
    });
    var dates = [];
    var taipeiToday = taipeiParts(new Date());
    for (var i = 6; i >= 0; i -= 1) {
      var d = new Date(Date.UTC(Number(taipeiToday.year), Number(taipeiToday.month) - 1, Number(taipeiToday.day) - i, 12));
      dates.push(taipeiDayKey(d));
    }
    var svg = svgNode("svg", { viewBox: "0 0 700 210", role: "img", "class": "trend-chart", "aria-label": "近七日公開報導所列共機架次與共艦艘次趨勢" });
    svg.appendChild(svgNode("text", { x: "12", y: "18" }, "每日最新公開數值；來源未提供者不繪製長條"));
    var max = 1;
    dates.forEach(function (day) {
      var row = byDay[day];
      if (row && row.indicators) max = Math.max(max, Number(row.indicators.aircraft) || 0, Number(row.indicators.ships) || 0);
    });
    dates.forEach(function (day, index) {
      var row = byDay[day];
      var x = 38 + index * 94;
      var aircraft = row && row.indicators && row.indicators.aircraft;
      var ships = row && row.indicators && row.indicators.ships;
      if (aircraft !== null && aircraft !== undefined && isFinite(Number(aircraft))) {
        var hA = Math.max(2, Number(aircraft) / max * 118);
        svg.appendChild(svgNode("rect", { x: String(x), y: String(166 - hA), width: "26", height: String(hA), rx: "4", "class": "trend-bars" }));
        svg.appendChild(svgNode("text", { x: String(x), y: String(158 - hA), "text-anchor": "middle" }, String(aircraft)));
      }
      if (ships !== null && ships !== undefined && isFinite(Number(ships))) {
        var hS = Math.max(2, Number(ships) / max * 118);
        svg.appendChild(svgNode("rect", { x: String(x + 30), y: String(166 - hS), width: "26", height: String(hS), rx: "4", "class": "trend-ships" }));
        svg.appendChild(svgNode("text", { x: String(x + 43), y: String(158 - hS), "text-anchor": "middle" }, String(ships)));
      }
      svg.appendChild(svgNode("text", { x: String(x + 24), y: "190", "text-anchor": "middle" }, day.slice(5)));
    });
    target.appendChild(svg);
    var legend = el("div", "trend-legend");
    legend.appendChild(el("span", "", "共機架次"));
    legend.appendChild(el("span", "ships", "共艦艘次"));
    target.appendChild(legend);
    var cutoff = Date.now() - 7 * 86400000;
    var recent = uniqueItems(rows.filter(function (row) { return new Date(row.published_at).getTime() >= cutoff; })).slice(0, 7);
    var reports = el("div", "trend-reports");
    recent.forEach(function (row) {
      var p = el("p", "", fmt(row.published_at, true) + "｜" + (row.indicators && row.indicators.aircraft != null ? row.indicators.aircraft + " 架次" : "架次未提供") + "｜" + row.title + " ");
      var href = safeUrl(row.url);
      if (href) { var anchor = el("a", "", "原始公告"); anchor.href = href; anchor.target = "_blank"; anchor.rel = "noopener noreferrer"; p.appendChild(anchor); }
      reports.appendChild(p);
    });
    if (!recent.length) reports.appendChild(el("p", "muted", "目前沒有近 7 日可列出的報導；尚無資料不代表沒有相關活動。"));
    target.appendChild(reports);
  }
  function showPla(data) {
    var rows = (data && data.data) || [];
    var latest = rows[0];
    var box = document.getElementById("pla-stats");
    if (!box) return;
    if (!latest) { box.innerHTML = '<p class="muted">目前沒有可確認的最新統計；尚無資料不代表零架次。</p>'; }
    else {
      var indicators = latest.indicators || {};
      box.textContent = "";
      var grid = el("div", "stat-grid");
      [["最新統計日期", fmt(latest.published_at, true)], ["偵獲共機架次", indicators.aircraft == null ? "未提供" : indicators.aircraft], ["逾越中線／進防空識別區", indicators.median_line_or_adiz == null ? "未提供" : indicators.median_line_or_adiz], ["共艦艘次", indicators.ships == null ? "未提供" : indicators.ships]].forEach(function (pair) {
        var stat = el("div", "stat"); stat.appendChild(el("small", "", pair[0])); stat.appendChild(el("strong", "", String(pair[1]))); grid.appendChild(stat);
      });
      box.appendChild(grid);
      box.appendChild(el("p", "", "主要活動空域：" + (latest.activity_areas || []).join("、") + "。國軍應對：" + (latest.response_summary || "來源未提供")));
      var url = safeUrl(latest.url);
      if (url) { var source = el("a", "read", "查看原始公告 ↗"); source.href = url; source.target = "_blank"; source.rel = "noopener noreferrer"; box.appendChild(source); }
    }
    var details = document.getElementById("pla-detail");
    if (details) renderPlaTrend(rows, details);
  }
  function renderHeroStats(news, plaData, partyStats) {
    var cutoff = Date.now() - 7 * 86400000;
    var reports = uniqueItems((news || []).filter(function (item) {
      var date = new Date(item.published_at);
      return !isNaN(date.getTime()) && date.getTime() >= cutoff;
    }));
    var reportNode = document.getElementById("hero-reports-7d");
    if (reportNode) reportNode.textContent = String(reports.length);

    if (plaData) {
      var rows = plaData.data || [];
      var indicators = rows.length ? (rows[0].indicators || {}) : {};
      var aircraft = indicators.aircraft == null ? "—" : String(indicators.aircraft);
      var ships = indicators.ships == null ? "—" : String(indicators.ships);
      var plaNode = document.getElementById("hero-pla");
      if (plaNode) plaNode.textContent = aircraft + " / " + ships;
    }
    if (partyStats) {
      var partyTotal = partyStats.reduce(function (total, entry) { return total + (Number(entry.count) || 0); }, 0);
      var partyNode = document.getElementById("hero-party-count");
      if (partyNode) partyNode.textContent = String(partyTotal);
    }
  }
  function renderWeekly(rows) {
    var summary = document.getElementById("weekly-summary");
    var highlights = document.getElementById("weekly-highlights");
    var timeline = document.getElementById("timeline-list");
    var cutoff = Date.now() - 7 * 86400000;
    var recent = (rows || []).filter(function (item) { return new Date(item.published_at).getTime() >= cutoff; });
    var unique = uniqueItems(recent);
    if (summary) {
      var counts = {};
      unique.forEach(function (item) { counts[item.category] = (counts[item.category] || 0) + 1; });
      var labels = Object.keys(counts).map(function (category) { return category + " " + counts[category] + " 則"; });
      summary.textContent = "近 7 日收錄 " + unique.length + " 則去重報導" + (labels.length ? "；" + labels.join("、") : "。") + "。僅代表本平台已收錄公開資訊。";
    }
    if (highlights) {
      highlights.textContent = "";
      unique.slice(0, 5).forEach(function (item) {
        var article = el("article", "digest-item");
        var heading = el("h3", ""); var link = el("a", "", item.title); link.href = safeUrl(item.url) || "#"; link.target = "_blank"; link.rel = "noopener noreferrer"; heading.appendChild(link); article.appendChild(heading);
        appendSummary(article, item, "");
        var meta = el("p", "", item.category + " · " + (item.source || "來源未提供") + " · " + fmt(item.published_at, true)); article.appendChild(meta);
        highlights.appendChild(article);
      });
      if (!unique.length) highlights.appendChild(el("p", "empty", "本週尚無符合日期範圍的報導；資料來源若暫停更新，請參照下方近期收錄列表。"));
    }
    if (timeline) {
      timeline.textContent = "";
      unique.slice(0, 8).forEach(function (item) {
        var event = el("article", "timeline-item");
        event.appendChild(el("time", "timeline-date", fmt(item.published_at)));
        var body = el("div", "");
        var heading2 = el("h3", ""); var link2 = el("a", "", item.title); link2.href = safeUrl(item.url) || "#"; link2.target = "_blank"; link2.rel = "noopener noreferrer"; heading2.appendChild(link2); body.appendChild(heading2);
        appendSummary(body, item, "");
        body.appendChild(el("p", "", item.category + " · " + (item.source || "來源未提供")));
        event.appendChild(body); timeline.appendChild(event);
      });
      if (!unique.length) timeline.appendChild(el("p", "empty", "近期公開報導尚未更新；這不代表沒有相關事件。"));
    }
  }
  function renderFactChecks(payload) {
    var host = document.getElementById("factcheck-list");
    if (!host || !payload || !Array.isArray(payload.data)) return;
    host.textContent = "";
    payload.data.slice(0, 12).forEach(function (item) {
      var article = el("article", "factcheck-card");
      var head = el("div", "factcheck-card-head");
      var verdict = String(item.verdict || "查核中");
      var verdictClass = verdict === "錯誤" || verdict === "不實" ? "verdict-red" : (verdict === "部分錯誤" || verdict === "證據不足" || verdict === "查核中" ? "verdict-amber" : "verdict-teal");
      head.appendChild(el("span", "verdict " + verdictClass, verdict));
      var time = el("time", "", fmt(item.published_at));
      time.dateTime = item.published_at || "";
      head.appendChild(time);
      article.appendChild(head);
      article.appendChild(el("h3", "", item.title || "查核報告"));
      var content = el("div", "factcheck-content");
      content.appendChild(el("h4", "", "網傳說法"));
      content.appendChild(el("p", "", item.claim || "原文未能擷取獨立的網傳說法摘要，請查看完整查核報告。"));
      content.appendChild(el("h4", "", "查核／報導說明"));
      var explanation = String(item.explanation || "請至原始報導閱讀說明。").replace(/。?來源：[^。]+$/, "");
      content.appendChild(el("p", "", explanation));
      article.appendChild(content);
      var footer = el("div", "factcheck-footer");
      footer.appendChild(el("span", "", item.source || "台灣事實查核中心"));
      var link = safeUrl(item.url);
      if (link) {
        var read = el("a", "read", "查看原始報導 ↗");
        read.href = link; read.target = "_blank"; read.rel = "noopener noreferrer";
        footer.appendChild(read);
      }
      article.appendChild(footer);
      host.appendChild(article);
    });
    if (!payload.data.length) host.appendChild(el("p", "empty", "目前沒有可顯示的查核報告；資料來源暫停時，頁面保留最近成功收錄內容。"));
  }
  function partyIcon(party) {
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    var colors = { "中國國民黨": "#2456a6", "台灣民眾黨": "#1b91bd", "民主進步黨": "#25834c", "無黨籍／地方團體／未能判定": "#687784" };
    var color = colors[party] || colors["無黨籍／地方團體／未能判定"];
    svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("class", "party-emblem"); svg.setAttribute("aria-hidden", "true");
    var circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    circle.setAttribute("cx", "12"); circle.setAttribute("cy", "12"); circle.setAttribute("r", "11"); circle.setAttribute("fill", color); svg.appendChild(circle);
    var mark;
    if (party === "中國國民黨") {
      mark = document.createElementNS("http://www.w3.org/2000/svg", "circle"); mark.setAttribute("cx", "12"); mark.setAttribute("cy", "12"); mark.setAttribute("r", "6"); mark.setAttribute("fill", "none"); mark.setAttribute("stroke", "#fff"); mark.setAttribute("stroke-width", "2");
    } else if (party === "台灣民眾黨") {
      mark = document.createElementNS("http://www.w3.org/2000/svg", "path"); mark.setAttribute("d", "M12 5 19 19H5z"); mark.setAttribute("fill", "none"); mark.setAttribute("stroke", "#fff"); mark.setAttribute("stroke-width", "2"); mark.setAttribute("stroke-linejoin", "round");
    } else if (party === "民主進步黨") {
      mark = document.createElementNS("http://www.w3.org/2000/svg", "path"); mark.setAttribute("d", "M6 18c0-8 4-12 12-12-1 8-5 12-12 12Z"); mark.setAttribute("fill", "none"); mark.setAttribute("stroke", "#fff"); mark.setAttribute("stroke-width", "2");
    } else {
      mark = document.createElementNS("http://www.w3.org/2000/svg", "path"); mark.setAttribute("d", "M12 4 20 12 12 20 4 12z"); mark.setAttribute("fill", "none"); mark.setAttribute("stroke", "#fff"); mark.setAttribute("stroke-width", "2");
    }
    svg.appendChild(mark); return svg;
  }
  function renderRanking(payload, filter) {
    var host = document.getElementById("politician-ranking-list");
    if (!host || !payload || !Array.isArray(payload.data)) return;
    var rows = payload.data.filter(function (item) { return !filter || filter === "全部" || item.party === filter; });
    host.textContent = "";
    rows.forEach(function (item) {
      var cardNode = el("article", "ranking-card");
      cardNode.dataset.party = item.party || "";
      var identity = el("div", "ranking-identity");
      identity.appendChild(el("span", "rank-number", "#" + String(item.rank || "").padStart(2, "0")));
      var avatar = el("div", "politician-avatar");
      var photo = safeUrl(item.photo_url);
      if (photo) {
        var image = el("img", "politician-photo"); image.src = photo; image.alt = item.name || "人物肖像"; image.loading = "lazy";
        image.onerror = function () { avatar.textContent = ""; avatar.classList.add("avatar-fallback"); avatar.appendChild(el("span", "politician-avatar-fallback", (item.name || "？").slice(0, 1))); };
        avatar.appendChild(image);
      } else {
        avatar.classList.add("avatar-fallback"); avatar.appendChild(el("span", "politician-avatar-fallback", (item.name || "？").slice(0, 1)));
      }
      identity.appendChild(avatar);
      var person = el("div", "ranking-person"); person.appendChild(el("h3", "", item.name || "未能判定"));
      var party = el("span", "party-name"); party.appendChild(partyIcon(item.party || "")); party.appendChild(document.createTextNode(item.party || "無黨籍／地方團體／未能判定"));
      person.appendChild(party); identity.appendChild(person); cardNode.appendChild(identity);

      var metrics = el("div", "ranking-metrics");
      var count = el("div", "contact-number"); count.appendChild(el("strong", "", String(Number(item.contact_count) || 0))); count.appendChild(el("span", "", "近 30 日接觸報導")); metrics.appendChild(count);
      var meter = el("div", "index-meter"); var meterHead = el("div", "index-meter-head"); meterHead.appendChild(el("strong", "", "公開接觸關注指數"));
      var score = Math.max(0, Math.min(100, Number(item.risk_index) || 0)); var level = item.risk_level || "低";
      meterHead.appendChild(el("span", "risk-level risk-" + level, level + " · " + score + "/100")); meter.appendChild(meterHead);
      var track = el("div", "index-track"); track.setAttribute("role", "meter"); track.setAttribute("aria-label", "公開接觸關注指數"); track.setAttribute("aria-valuemin", "0"); track.setAttribute("aria-valuemax", "100"); track.setAttribute("aria-valuenow", String(score));
      var fill = el("span"); fill.style.width = score + "%"; track.appendChild(fill); meter.appendChild(track);
      var details = el("details"); details.appendChild(el("summary", "", "查看計分明細")); var basis = el("ul", "index-basis");
      (item.index_basis || []).forEach(function (line) { basis.appendChild(el("li", "", line)); }); details.appendChild(basis); meter.appendChild(details); metrics.appendChild(meter); cardNode.appendChild(metrics);

      var recent = el("div", "ranking-recent"); recent.appendChild(el("h4", "", "近期公開接觸")); var list = el("ul");
      (item.recent_contacts || []).slice(0, 3).forEach(function (contact) {
        var row = el("li"); row.appendChild(el("time", "", fmt(contact.date, true))); row.appendChild(el("span", "", contact.itinerary_tag || "公開接觸"));
        var url = safeUrl(contact.url); if (url) { var anchor = el("a", "", (contact.title || "原始報導") + " · " + (contact.source || "來源") + " ↗"); anchor.href = url; anchor.target = "_blank"; anchor.rel = "noopener noreferrer"; row.appendChild(anchor); }
        list.appendChild(row);
      });
      if (!(item.recent_contacts || []).length) list.appendChild(el("li", "", "近 30 日無事件。"));
      recent.appendChild(list); cardNode.appendChild(recent); host.appendChild(cardNode);
    });
    if (!rows.length) host.appendChild(el("p", "empty", "目前沒有符合此政黨篩選條件的人物。"));
  }
  function getJson(path) {
    var separator = path.indexOf("?") >= 0 ? "&" : "?";
    return fetch(path + separator + "_t=" + Date.now(), { cache: "no-store" }).then(function (response) {
      if (!response.ok) throw new Error("HTTP " + response.status);
      return response.json();
    });
  }
  function initChecklist() {
    var checks = document.querySelectorAll("[data-check]");
    var storageKey = "cross-strait-pretrip-checklist-v1";
    var state = {};
    try { state = JSON.parse(localStorage.getItem(storageKey) || "{}"); } catch (error) { state = {}; }
    function updateProgress() {
      var total = checks.length;
      var completed = 0;
      Array.prototype.forEach.call(checks, function (input) { if (input.checked) completed += 1; });
      var text = document.getElementById("checklist-progress-text");
      var track = document.getElementById("checklist-progress");
      var fill = document.getElementById("checklist-progress-fill");
      if (text) text.textContent = "已完成 " + completed + " / " + total + " 項";
      if (track) track.setAttribute("aria-valuenow", String(completed));
      if (fill) fill.style.width = (total ? completed / total * 100 : 0) + "%";
    }
    Array.prototype.forEach.call(checks, function (input) {
      input.checked = !!state[input.dataset.check];
      input.addEventListener("change", function () {
        state[input.dataset.check] = input.checked;
        try { localStorage.setItem(storageKey, JSON.stringify(state)); } catch (error) { /* 私密瀏覽模式可能停用儲存 */ }
        updateProgress();
      });
    });
    updateProgress();
    var reset = document.getElementById("checklist-reset");
    if (reset) reset.addEventListener("click", function () {
      state = {};
      Array.prototype.forEach.call(checks, function (input) { input.checked = false; });
      try { localStorage.removeItem(storageKey); } catch (error) { /* 清單仍已在畫面重設 */ }
      updateProgress();
    });
  }
  function boot() {
    try {
      var savedTheme = localStorage.getItem("news-theme");
      if (savedTheme === "dark" || savedTheme === "light") root.setAttribute("data-theme", savedTheme);
    } catch (error) { /* 使用系統預設外觀 */ }
    var theme = document.getElementById("theme");
    if (theme) theme.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("news-theme", next); } catch (error) { /* 外觀仍可在本次瀏覽切換 */ }
    });
    initChecklist();
    var filters = document.getElementById("filters");
    if (filters) filters.addEventListener("click", function (event) {
      var button = event.target.closest("button[data-cat]");
      if (!button) return;
      selected = button.dataset.cat;
      applyFilter();
    });
    var search = document.getElementById("search");
    if (search) search.addEventListener("input", function (event) { query = event.target.value.trim().toLocaleLowerCase(); visibleLimit = pageSize; renderNews(); });
    var resetParty = document.getElementById("party-reset");
    if (resetParty) resetParty.addEventListener("click", function () { partyContactFilter = ""; renderBars(partyContactFilter); });
    var loadMore = document.getElementById("load-more");
    if (loadMore) loadMore.addEventListener("click", function () { visibleLimit += pageSize; renderNews(); });
    var rankingFilters = document.getElementById("ranking-party-filters");
    if (rankingFilters) rankingFilters.addEventListener("click", function (event) {
      var button = event.target.closest("button[data-ranking-party]");
      if (!button || !rankingPayload) return;
      rankingFilter = button.dataset.rankingParty;
      Array.prototype.forEach.call(rankingFilters.querySelectorAll("button[data-ranking-party]"), function (node) { node.classList.toggle("is-active", node === button); node.setAttribute("aria-pressed", node === button ? "true" : "false"); });
      renderRanking(rankingPayload, rankingFilter);
    });
    var refreshButton = document.getElementById("refresh-now");
    if (refreshButton) refreshButton.addEventListener("click", function () { refreshAllData(true); });
    refreshAllData(false);
    window.setInterval(function () { refreshAllData(false); }, 300000);
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden && Date.now() - lastCheckAt >= 300000) refreshAllData(false);
    });
  }

  function updateRefreshStatus() {
    var status = document.getElementById("auto-refresh-status");
    if (!status) return;
    var time = lastCheckAt ? new Intl.DateTimeFormat("zh-TW", { timeZone: "Asia/Taipei", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(new Date(lastCheckAt)) : "—";
    status.textContent = "每 5 分鐘自動檢查｜上次檢查 " + time;
  }
  function renderSourceHealth(payload) {
    var node = document.getElementById("source-health");
    if (!node || !payload || !payload.summary) return;
    var summary = payload.summary;
    var checked = Number(summary.checked) || 0;
    var success = Number(summary.success) || 0;
    var empty = Number(summary.empty) || 0;
    var errors = Number(summary.error) || 0;
    if (!checked) {
      node.textContent = "來源狀態：尚無檢查紀錄";
      node.dataset.state = "unknown";
      return;
    }
    node.textContent = "來源狀態：成功 " + success + "、無新項目 " + empty + (errors ? "、暫時失敗 " + errors : "、失敗 0") + "（共檢查 " + checked + " 項）";
    node.dataset.state = errors ? (success ? "partial" : "error") : "success";
  }
  function refreshAllData(isManual) {
    if (refreshInFlight) return Promise.resolve(false);
    refreshInFlight = true;
    var button = document.getElementById("refresh-now");
    if (button) { button.disabled = true; button.setAttribute("aria-busy", "true"); }
    function optional(path) { return getJson(path).catch(function () { return null; }); }
    return Promise.all([
      getJson("data/news.json"), optional("data/pla_activity.json"), optional("data/politicians_visit.json"),
      optional("data/cyber_cognitive.json"), optional("data/party_contact.json"), optional("data/factcheck.json"),
      optional("data/politician_ranking.json"), optional("data/source_health.json")
    ]).then(function (result) {
      lastCheckAt = Date.now();
      updateRefreshStatus();
      if (result[7]) renderSourceHealth(result[7]);
      var newsPayload = result[0];
      var updated = String(newsPayload.updated_at || "");
      if (lastUpdatedAt && updated === lastUpdatedAt) return false;
      lastUpdatedAt = updated;
      allNews = uniqueItems(newsPayload.data || []);
      renderNews();
      if (result[1]) plaPayload = result[1];
      if (result[2]) visitsPayload = result[2];
      if (result[3]) cyberPayload = result[3];
      if (result[5]) factcheckPayload = result[5];
      if (plaPayload) {
        showPla(plaPayload);
        renderGrid("pla-news", (plaPayload.data || []).map(normalize));
      }
      if (visitsPayload) renderGrid("visit-news", (visitsPayload.data || []).map(normalize));
      if (cyberPayload) renderGrid("cyber-news", (cyberPayload.data || []).map(normalize));
      if (result[4] && Array.isArray(result[4].data)) { partyData = result[4].data; partyLoaded = true; }
      if (partyLoaded) renderBars(partyContactFilter);
      renderHeroStats(allNews, plaPayload, partyLoaded ? partyData : null);
      renderWeekly(allNews);
      if (factcheckPayload) renderFactChecks(factcheckPayload);
      if (result[6]) rankingPayload = result[6];
      if (rankingPayload) {
        renderRanking(rankingPayload, rankingFilter);
        var rankingFilters = document.getElementById("ranking-party-filters");
        if (rankingFilters) Array.prototype.forEach.call(rankingFilters.querySelectorAll("button[data-ranking-party]"), function (node) {
          var active = node.dataset.rankingParty === rankingFilter;
          node.classList.toggle("is-active", active); node.setAttribute("aria-pressed", active ? "true" : "false");
        });
      }
      var freshness = document.getElementById("freshness");
      if (updated && freshness) freshness.textContent = "資料更新時間：" + fmt(updated);
      var footerUpdated = document.getElementById("updated-at");
      if (updated && footerUpdated) footerUpdated.textContent = "資料更新：" + fmt(updated);
      updateRefreshStatus();
      return true;
    }).catch(function () {
      lastCheckAt = Date.now();
      updateRefreshStatus();
      var freshness = document.getElementById("freshness");
      if (freshness && !lastUpdatedAt) freshness.textContent = "資料更新狀態：連線失敗，顯示預先收錄資料";
      return false;
    }).then(function (changed) {
      if (button) { button.disabled = false; button.removeAttribute("aria-busy"); }
      refreshInFlight = false;
      return changed;
    }, function (error) {
      if (button) { button.disabled = false; button.removeAttribute("aria-busy"); }
      refreshInFlight = false;
      throw error;
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
}());
