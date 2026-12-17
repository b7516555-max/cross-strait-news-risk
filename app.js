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
  var eventPayload = null;
  var eventRows = [];
  var eventArchiveRows = [];
  var eventArchiveLoaded = false;
  var eventArchivePromise = null;
  var eventSearchActive = false;
  var plaRange = 7;
  var lastUpdatedAt = "";
  var lastCheckAt = 0;
  var refreshInFlight = false;
  var visibleLimit = 18;
  var pageSize = 18;
  var fallbackImage = "assets/news-placeholder.svg?v=20261202-2";
  function hasRealImage(item) { return !!(item && item.thumbnail_url && item.thumbnail_url.indexOf("news-placeholder") === -1 && item.thumbnail_url.indexOf("placehold.co") === -1 && safeUrl(item.thumbnail_url)); }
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
    var imageLink = el("a"); imageLink.href = safeUrl(item.url) || "#"; imageLink.target = "_blank"; imageLink.rel = "noopener noreferrer";
    imageLink.setAttribute("aria-label", "開啟原始報導：" + item.title);
    var image = el("img");
    var isPlaceholder = !hasRealImage(item);
    image.src = safeUrl(item.thumbnail_url) || "";
    image.alt = "";
    image.loading = "lazy";
    image.referrerPolicy = "no-referrer";
    var credit = el("span", "img-credit", item.source || "");
    image.onerror = function () { image.onerror = null; imageBox.remove(); article.classList.add("text-only"); };
    imageLink.appendChild(image); imageLink.appendChild(credit);
    imageBox.appendChild(imageLink);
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
    if (isPlaceholder) article.classList.add("text-only"); else article.appendChild(imageBox);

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
    var fragment = document.createDocumentFragment();
    unique.forEach(function (item) {
      var url = safeUrl(item.url);
      if (url && playing[url]) { fragment.appendChild(playing[url]); delete playing[url]; }
      else fragment.appendChild(card(item));
    });
    Object.keys(playing).forEach(function (url) { fragment.appendChild(playing[url]); });
    grid.appendChild(fragment);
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
      return item.category !== "待分類公開報導" && (selected === "全部" || item.category === selected) && (item.title + " " + item.source).toLocaleLowerCase().indexOf(query) >= 0;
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
      var fragment = document.createDocumentFragment();
      unique.slice(0, visibleLimit).forEach(function (item) {
        var url = safeUrl(item.url);
        if (url && playing[url]) { fragment.appendChild(playing[url]); delete playing[url]; }
        else fragment.appendChild(card(item));
      });
      Object.keys(playing).forEach(function (url) { fragment.appendChild(playing[url]); });
      grid.appendChild(fragment);
    }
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
      var fill = el("span", "bar-fill" + (count ? "" : " is-zero"));
      fill.style.width = (count ? Math.max(3, 100 * count / max) : 0) + "%";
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
      if(event.contact_types&&event.contact_types.length)itemCard.appendChild(el("div","event-types",event.contact_types.join(" · ")));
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
  function renderPlaTrend(rows, target, rangeDays) {
    target.textContent = "";
    rangeDays=Number(rangeDays)||7;
    var cutoff=Date.now()-rangeDays*86400000, byDay={};
    (rows||[]).forEach(function(row){var key=String(row.observation_date||"");var date=new Date(key+"T12:00:00+08:00");if(!/^\d{4}-\d{2}-\d{2}$/.test(key)||isNaN(date.getTime())||date.getTime()<cutoff)return;if(!byDay[key])byDay[key]=row;});
    var dates=Object.keys(byDay).sort();
    var note=document.getElementById("pla-period-note");if(note)note.textContent="期間內可驗證統計日："+dates.length+" 日；僅加總來源明載的每日架次，不推算戰爭機率。";
    if(!dates.length){target.appendChild(el("p","empty","此期間尚無可驗證的歷史統計資料。"));return;}
    var buckets=[];
    if(rangeDays<=30)dates.forEach(function(day){buckets.push({label:day.slice(5),rows:[byDay[day]]});});
    else {
      var span=rangeDays<=90?7:30, map={};
      dates.forEach(function(day){var date=new Date(day+"T12:00:00+08:00");var start=new Date(date.getTime());start.setDate(start.getDate()-((start.getDay()+6)%7));var key=taipeiDayKey(start);if(!map[key])map[key]=[];map[key].push(byDay[day]);});
      Object.keys(map).sort().forEach(function(key){buckets.push({label:key.slice(5),rows:map[key]});});
    }
    if(buckets.length>28)buckets=buckets.slice(-28);
    var width=700,step=(width-70)/Math.max(1,buckets.length),svg=svgNode("svg",{viewBox:"0 0 700 230",role:"img","class":"trend-chart","aria-label":"近"+rangeDays+"日公開資料所列共機與共艦架次趨勢"});
    svg.appendChild(svgNode("text",{x:"12",y:"18"},"分組期間內公開數值加總；缺漏日不補值。"));
    var max=1;buckets.forEach(function(bucket){bucket.air=0;bucket.ships=0;bucket.airSeen=false;bucket.shipSeen=false;bucket.rows.forEach(function(row){if(row.aircraft!=null&&isFinite(Number(row.aircraft))){bucket.air+=Number(row.aircraft);bucket.airSeen=true;}if(row.ships!=null&&isFinite(Number(row.ships))){bucket.ships+=Number(row.ships);bucket.shipSeen=true;}});max=Math.max(max,bucket.air,bucket.ships);});
    buckets.forEach(function(bucket,i){var x=40+i*step,barW=Math.max(4,Math.min(16,step*.32));
      [[bucket.air,bucket.airSeen,0,"trend-bars"],[bucket.ships,bucket.shipSeen,barW+2,"trend-ships"]].forEach(function(v){if(!v[1])return;var h=Math.max(2,v[0]/max*145);svg.appendChild(svgNode("rect",{x:String(x+v[2]),y:String(190-h),width:String(barW),height:String(h),rx:"3","class":v[3]}));});
      var every=buckets.length>14?Math.ceil(buckets.length/10):1;if(i%every===0||i===buckets.length-1)svg.appendChild(svgNode("text",{x:String(x+barW),y:"212","text-anchor":"middle"},bucket.label));
    });
    target.appendChild(svg);var legend=el("div","trend-legend");legend.appendChild(el("span","","共機架次"));legend.appendChild(el("span","ships","共艦艘次"));target.appendChild(legend);
    var reports=el("div","trend-reports");buckets.slice(-7).reverse().forEach(function(bucket){var total=bucket.airSeen||bucket.shipSeen?((bucket.airSeen?bucket.air+" 架次":"共機未提供")+"｜"+(bucket.shipSeen?bucket.ships+" 艘次":"共艦未提供")):"數字未提供";var p=el("p","",bucket.label+"｜"+total+"｜"+bucket.rows.length+" 筆公開公告 ");var row=bucket.rows[0],href=safeUrl(row.url);if(href){var link=el("a","","原始公告");link.href=href;link.target="_blank";link.rel="noopener noreferrer";p.appendChild(link);}reports.appendChild(p);});target.appendChild(reports);
  }
  function showPla(data) {
    var rows = (data && data.data) || [];
    var latest = rows[0];
    var box = document.getElementById("pla-stats");
    if (!box) return;
    if (!latest) { box.innerHTML = '<p class="muted">目前沒有可確認的最新統計；尚無資料不代表零架次。</p>'; }
    else {
      var indicators = latest;
      box.textContent = "";
      var obsDate = new Date(String(latest.observation_date || "") + "T12:00:00+08:00");
      if (!isNaN(obsDate.getTime())) {
        var staleDays = Math.floor((Date.now() - obsDate.getTime()) / 86400000);
        if (staleDays > 3) box.appendChild(el("p", "data-delay", "⚠ 資料延遲：最新統計距今 " + staleDays + " 天，官方公告尚未更新或擷取異常，請以原始來源為準。"));
      }
      var grid = el("div", "stat-grid");
      [["最新統計日期", latest.observation_date || "資料尚未取得"], ["偵獲共機架次", indicators.aircraft == null ? "資料尚未取得" : indicators.aircraft], ["逾越中線／相關空域架次", indicators.median_line_or_adiz == null ? "資料尚未取得" : indicators.median_line_or_adiz], ["共艦艘次", indicators.ships == null ? "資料尚未取得" : indicators.ships], ["公務船艘次", indicators.official_vessels == null ? "資料尚未取得" : indicators.official_vessels]].forEach(function (pair) {
        var stat = el("div", "stat"); stat.appendChild(el("small", "", pair[0])); stat.appendChild(el("strong", "", String(pair[1]))); grid.appendChild(stat);
      });
      box.appendChild(grid);
      box.appendChild(el("p", "", "統計期間（台灣時間）：" + fmt(latest.period_start) + " 至 " + fmt(latest.period_end) + "。來源：" + (latest.source_name || "未提供") + "；狀態：" + (latest.verification_status || "未提供") + "。活動空域：" + (latest.activity_areas || []).join("、") + "。國軍應對：" + (latest.response_summary || "來源未提供")));
      var url = safeUrl(latest.source_url);
      if (url) { var source = el("a", "read", "查看原始公告 ↗"); source.href = url; source.target = "_blank"; source.rel = "noopener noreferrer"; box.appendChild(source); }
    }
    var details = document.getElementById("pla-detail");
    if (details) renderPlaTrend(rows, details, plaRange);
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
      var indicators = rows.length ? rows[0] : {};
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
  function isRelevantFactCheck(item) {
    var title = String(item.title || "").toLowerCase();
    var text = [item.title, item.claim, item.explanation].join(" ").toLowerCase();
    if (["podcast", "活動報名", "講座活動", "徵才", "招募會員", "募款"].some(function (term) { return title.indexOf(term) >= 0; })) return false;
    var securityTerms = ["中國海關", "中國", "中共", "兩岸", "台海", "國台辦", "統戰", "境外勢力", "國安", "國家安全", "國防", "共機", "共艦", "間諜", "滲透", "對台", "反滲透"];
    var electionTerms = ["選舉", "投票", "選務", "作票", "介選"];
    var misinformationTerms = ["假訊息", "錯假訊息", "謠言", "網傳", "網路流傳", "不實", "造假", "查核", "澄清", "闢謠"];
    var cyberTerms = ["深偽", "deepfake", "認知作戰", "網軍", "駭客攻擊", "網路攻擊", "資安威脅", "個資外洩", "ai變造", "藍色天空1010"];
    var has = function (terms) { return terms.some(function (term) { return text.indexOf(term.toLowerCase()) >= 0; }); };
    return has(securityTerms) || (has(electionTerms) && has(misinformationTerms)) || has(cyberTerms);
  }
  function isPlaBoardItem(item) {
    var title = String(item.title || ""), text = title + " " + String(item.summary || ""), source = String(item.source || "");
    if ((/國防部|空軍/.test(source) || /mnd\.gov\.tw/.test(String(item.url || ""))) && /海、?空域動態|臺海周邊.*動態|台海周邊.*動態/.test(title)) return true;
    if (/俄軍|烏軍|MQ-9B|教召|預算|採購|軍購/.test(text)) return false;
    return /(共機|共艦)/.test(text) && /\d+\s*(架次|架|艘次|艘)/.test(text) && /(偵獲|擾台|嚴密監控|侵擾|越中線|逾越|海、?空域動態)/.test(text);
  }
  function renderFactChecks(payload) {
    var host = document.getElementById("factcheck-list");
    if (!host || !payload || !Array.isArray(payload.data)) return;
    host.textContent = "";
    var relevant = payload.data.filter(isRelevantFactCheck);
    relevant.slice(0, 12).forEach(function (item) {
      var article = el("article", "factcheck-card");
      var head = el("div", "factcheck-card-head");
      var verdict = ["錯誤", "不實", "部分錯誤", "事實釐清", "證據不足", "正確", "部分屬實", "真實"].indexOf(String(item.verdict || "")) >= 0 ? String(item.verdict) : "";
      var verdictClass = verdict === "錯誤" || verdict === "不實" ? "verdict-red" : (verdict === "部分錯誤" || verdict === "證據不足" ? "verdict-amber" : "verdict-teal");
      if (verdict) head.appendChild(el("span", "verdict " + verdictClass, verdict));
      var time = el("time", "", fmt(item.published_at));
      time.dateTime = item.published_at || "";
      head.appendChild(time);
      article.appendChild(head);
      article.appendChild(el("h3", "", item.title || "查核報告"));
      var content = el("div", "factcheck-content");
      if (item.claim && !redundantSummary(item.claim, item.title, item.source)) {
        content.appendChild(el("h4", "", "網傳說法"));
        content.appendChild(el("p", "", item.claim));
      }
      var explanation = String(item.explanation || "").replace(/。?來源：[^。]+$/, "");
      if (explanation && !redundantSummary(explanation, item.title, item.source)) {
        content.appendChild(el("h4", "", "查核／報導說明"));
        content.appendChild(el("p", "", explanation));
      }
      if (content.childNodes.length) article.appendChild(content);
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
    if (!relevant.length) host.appendChild(el("p", "empty", "目前沒有符合本站兩岸、國安、選舉資訊或資安主題的查核報告；一般健康、生活與機構消息不列入本專區。"));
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

  function initMobile() {
    var menuBtn = document.getElementById("mobile-menu");
    var searchBtn = document.getElementById("mobile-search");
    if (menuBtn) menuBtn.addEventListener("click", function () {
      var open = document.body.classList.toggle("nav-open");
      menuBtn.setAttribute("aria-expanded", String(open));
    });
    if (searchBtn) searchBtn.addEventListener("click", function () {
      var target = document.getElementById("event-search") || document.getElementById("search");
      if (target) target.scrollIntoView({ behavior: "smooth" });
      var input = document.getElementById("search");
      if (input) setTimeout(function () { input.focus(); }, 450);
    });
    var tickerBar = document.querySelector(".ticker-bar");
    if (tickerBar) tickerBar.addEventListener("click", function (e) {
      if (window.matchMedia("(max-width: 767px)").matches && !tickerBar.classList.contains("ticker-expanded")) {
        e.preventDefault(); tickerBar.classList.add("ticker-expanded");
      }
    });
    ["news-list", "pla-news", "visit-news", "cyber-news", "factcheck-news", "politician-ranking"].forEach(function (id) {
      var section = document.getElementById(id);
      if (!section || section.querySelector(".mobile-more")) return;
      var btn = el("button", "mobile-more", "展開更多"); btn.type = "button";
      btn.addEventListener("click", function () {
        var expanded = section.classList.toggle("mobile-expanded");
        btn.textContent = expanded ? "收合" : "展開更多";
      });
      section.appendChild(btn);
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
    setupTickerMarquee(document.getElementById("front-ticker"));
    function updateOfflineNotice() {
      var notice = document.getElementById("offline-status-banner");
      if (!navigator.onLine) {
        if (!notice) {
          notice = document.createElement("div");
          notice.id = "offline-status-banner";
          notice.className = "offline-banner";
          notice.setAttribute("role", "status");
          notice.textContent = "目前離線：畫面中的動態觀測資料可能過期，請恢復連線後重新更新；未知資料不等於零。";
          document.body.insertBefore(notice, document.body.firstChild);
        }
      } else if (notice) {
        notice.remove();
      }
    }
    window.addEventListener("online", updateOfflineNotice);
    window.addEventListener("offline", updateOfflineNotice);
    updateOfflineNotice();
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
    initMobile();
    var filters = document.getElementById("filters");
    if (filters) filters.addEventListener("click", function (event) {
      var button = event.target.closest("button[data-cat]");
      if (!button) return;
      selected = button.dataset.cat;
      applyFilter();
    });
    var search = document.getElementById("search");
    if (search) search.addEventListener("input", function (event) { query = event.target.value.trim().toLocaleLowerCase(); visibleLimit = pageSize; renderNews(); });
    ["event-query","event-from","event-to","event-category","event-evidence","event-source","event-verification"].forEach(function(id){var field=document.getElementById(id);if(field)field.addEventListener("input",renderEventExplorer);if(field&&field.tagName==="SELECT")field.addEventListener("change",renderEventExplorer);});
    var eventSection=document.getElementById("event-search");
    if(eventSection){
      eventSection.addEventListener("focusin",activateEventSearch,{once:true});
      eventSection.addEventListener("click",activateEventSearch,{once:true});
      if(location.hash==="#event-search"){
        activateEventSearch();
      }else if("IntersectionObserver" in window){
        var eventObserver=new IntersectionObserver(function(entries){if(entries.some(function(entry){return entry.isIntersecting;})){eventObserver.disconnect();activateEventSearch();}},{rootMargin:"240px 0px"});
        eventObserver.observe(eventSection);
      }
    }
    var exportButton=document.getElementById("export-events");if(exportButton)exportButton.addEventListener("click",function(){activateEventSearch();loadEventArchive().then(function(){if(eventArchiveLoaded)exportEventsCsv();});});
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
    var rangeSelector=document.getElementById("pla-range");if(rangeSelector)rangeSelector.addEventListener("change",function(){plaRange=Number(rangeSelector.value)||7;if(plaPayload)showPla(plaPayload);});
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
    var empty = Number(summary.no_new_items || summary.empty) || 0;
    var errors = Number(summary.error) || 0;
    if (!checked) {
      node.textContent = "來源狀態：尚無檢查紀錄";
      node.dataset.state = "unknown";
      return;
    }
    var stale = Number(summary.stale) || 0;
    node.textContent = "來源狀態：成功 " + success + "、無新項目 " + empty + (errors ? "、連線／解析／服務異常 " + errors : "、異常 0") + (stale ? "、資料延遲 " + stale + " 項（共機每日數據過期）" : "") + "（共檢查 " + checked + " 項）";
    node.dataset.state = (errors || stale) ? (success ? "partial" : "error") : "success";
    var util = document.getElementById("utility-status");
    if (util) util.textContent = "來源監控：成功 " + success + " · 異常 " + errors + (stale ? " · 資料延遲 " + stale : "");
  }
  function renderEventCards(targetId, rows, emptyText) {
    var host=document.getElementById(targetId);if(!host)return;host.textContent="";
    if(targetId==="national-security-list"||targetId==="maritime-list"){var section=host.closest("section");if(section)section.hidden=!(rows&&rows.length);}
    if(!rows||!rows.length){host.appendChild(el("p","empty",emptyText||"資料尚未取得"));return;}
    var fragment=document.createDocumentFragment();
    rows.slice(0,30).forEach(function(row){
      var cardNode=el("article","event-card");var title=el("h3","",row.title||"未提供標題");if(row.id){var detail=el("a","event-detail-link","查看事件詳情 ↗");detail.href="events/"+encodeURIComponent(row.id)+"/";title.appendChild(document.createTextNode(" "));title.appendChild(detail);}cardNode.appendChild(title);
      cardNode.appendChild(el("p","event-summary",row.summary||"原始來源未提供摘要。"));
      var tags=el("div","event-tags");tags.appendChild(el("span","tag","佐證 "+(row.evidence_level||"D")));tags.appendChild(el("span","tag",row.verification_status||"待查證"));
      if(row.judicial_status&&row.judicial_status!=="未提供")tags.appendChild(el("span","tag",row.judicial_status));
      if(row.attribution_status)tags.appendChild(el("span","tag",row.attribution_status));cardNode.appendChild(tags);
      var date=el("p","event-meta","事件日期："+(row.event_date?fmt(row.event_date,true):"來源未提供")+"｜發布日期："+(row.published_at?fmt(row.published_at,true):"未提供"));cardNode.appendChild(date);
      (row.sources||[]).forEach(function(source){var url=safeUrl(source.url);if(url){var a=el("a","read",(source.name||"原始來源")+" ↗");a.href=url;a.target="_blank";a.rel="noopener noreferrer";cardNode.appendChild(a);}});
      fragment.appendChild(cardNode);
    });
    host.appendChild(fragment);
  }
  function renderSecurityMetrics(pla,events,visits,checks,health){
    var host=document.getElementById("security-metrics");if(!host)return;host.textContent="";
    var recentCut=Date.now()-30*86400000;
    function recentCount(rows){return (rows||[]).filter(function(x){var d=new Date(x.event_date||x.published_at);return !isNaN(d.getTime())&&d.getTime()>=recentCut;}).length;}
    var latest=(pla&&pla.data&&pla.data[0])||null,ind=latest||{};
    var rows=(events&&events.data)||[];var dataChecks=(checks&&checks.data)||[];
    var byCat={};rows.forEach(function(x){byCat[x.category]=(byCat[x.category]||[]).concat(x);});
    var visitEvents=byCat["兩岸交流"];
    var metrics=[
      ["最新共機架次",latest&&ind.aircraft!=null?String(ind.aircraft):"資料尚未取得",latest?"統計日 "+latest.observation_date+"；原始來源可查":"統計期間與來源尚未取得","#pla-title"],
      ["最新共艦艘次",latest&&ind.ships!=null?String(ind.ships):"資料尚未取得",latest?"統計日 "+latest.observation_date+"；原始來源可查":"統計期間與來源尚未取得","#pla-title"],
      ["穿越中線／相關空域架次",latest&&ind.median_line_or_adiz!=null?String(ind.median_line_or_adiz):"資料尚未取得",latest?"統計日 "+latest.observation_date+"；原始來源可查":"統計期間與來源尚未取得","#pla-title"],
      ["近 30 日公開國安案件",byCat["國安案件"]?recentCount(byCat["國安案件"]):"資料尚未取得","近 30 日公開事件；司法程序以來源為準","#national-security"],
      ["近 30 日海上安全事件",byCat["海域安全"]?recentCount(byCat["海域安全"]):"資料尚未取得","近 30 日公開事件；未確認者不歸因","#maritime-safety"],
      ["近 30 日事實查核事件",dataChecks.length?recentCount(dataChecks):"資料尚未取得","近 30 日已收錄查核資料","#factcheck-news"],
      ["近 30 日公開交流事件",visitEvents?recentCount(visitEvents):"資料尚未取得","依跨媒體去重事件計算；不代表完整行程","#visit-news"],
      ["資料來源更新狀態",health&&health.summary&&Number(health.summary.checked)>0?((Number(health.summary.success)||0)+" 個來源成功；"+(Number(health.summary.error)||0)+" 個來源異常"):"資料尚未取得","連線、解析與無新項目分開記錄","#source-health"]
    ];
    metrics=metrics.filter(function(item){return item[1]!=="資料尚未取得";});
    var dashboard=host.closest("section");if(dashboard)dashboard.hidden=!metrics.length;
    metrics.forEach(function(item){var a=el("a","security-metric");a.href=item[3];a.appendChild(el("span","security-metric-label",item[0]));a.appendChild(el("strong","security-metric-value",item[1]));a.appendChild(el("small","",item[2]));host.appendChild(a);});
  }
  function renderEventExplorer(){
    if (!eventSearchActive) return;
    var q=(document.getElementById("event-query")||{}).value||"";q=q.toLocaleLowerCase().trim();
    var from=(document.getElementById("event-from")||{}).value||"",to=(document.getElementById("event-to")||{}).value||"";
    var category=(document.getElementById("event-category")||{}).value||"",evidence=(document.getElementById("event-evidence")||{}).value||"";
    var source=(document.getElementById("event-source")||{}).value||"",verification=(document.getElementById("event-verification")||{}).value||"";
    var filtered=eventRows.filter(function(row){var date=(row.event_date||row.published_at||"").slice(0,10);var sourceNames=(row.sources||[]).map(function(s){return s.name;});var search=[row.title,row.summary,row.category].concat(sourceNames).join(" ").toLocaleLowerCase();return (!q||search.indexOf(q)>=0)&&(!from||date>=from)&&(!to||date<=to)&&(!category||row.category===category)&&(!evidence||row.evidence_level===evidence)&&(!source||sourceNames.indexOf(source)>=0)&&(!verification||row.verification_status===verification);});
    var host=document.getElementById("event-search-results");if(!host)return;renderEventCards("event-search-results",filtered,"找不到符合條件的事件；若資料來源尚未完成更新，請稍後再查。");
    var status=document.getElementById("event-search-status");if(status&&status.dataset.archiveState!=="error")status.textContent="目前顯示 "+filtered.length+" / "+eventRows.length+" 筆可查詢事件（含目前及封存資料）";
    return filtered;
  }
  function populateEventFilters(){
    [["event-source",function(x){return (x.sources||[]).map(function(s){return s.name;});}],["event-verification",function(x){return [x.verification_status||""];}]].forEach(function(pair){var node=document.getElementById(pair[0]);if(!node)return;var selectedValue=node.value;var values={};eventRows.forEach(function(row){pair[1](row).forEach(function(value){if(value)values[value]=1;});});node.textContent="";node.appendChild(el("option","",pair[0]==="event-source"?"全部來源":"全部狀態"));Object.keys(values).sort().forEach(function(value){var option=el("option","",value);option.value=value;node.appendChild(option);});node.value=selectedValue;});
  }
  function renderUnifiedTimeline(){
    var host=document.getElementById("timeline-list");if(!host)return;host.textContent="";
    var rows=eventRows.slice().sort(function(a,b){return new Date(b.event_date||b.published_at||0)-new Date(a.event_date||a.published_at||0);}).slice(0,8);
    if(!rows.length){host.appendChild(el("p","empty","尚無可列入時間軸的事件資料。"));return;}
    rows.forEach(function(row){var item=el("article","timeline-item");var eventDate=row.event_date?fmt(row.event_date,true):"事件日未提供";item.appendChild(el("time","timeline-date",eventDate+"｜發布 "+fmt(row.published_at,true)));var body=el("div");body.appendChild(el("span","tag",row.category||"公開事件"));body.appendChild(el("h3","",row.title||"未提供標題"));if(row.summary)body.appendChild(el("p","summary",row.summary));var src=(row.sources||[])[0];if(src&&safeUrl(src.url)){var a=el("a","","查看原始來源 ↗");a.href=safeUrl(src.url);a.target="_blank";a.rel="noopener noreferrer";body.appendChild(a);}item.appendChild(body);host.appendChild(item);});
  }
  function csvCell(value){var text=String(value==null?"":value);if(/^[\u0000-\u0020]*[=+\-@]/.test(text))text="\'"+text;return '"'+text.replace(/"/g,'""')+'"';}
  function exportEventsCsv(){var rows=renderEventExplorer();var columns=["id","title","category","subcategory","event_date","published_at","summary","evidence_level","verification_status","attribution_status","judicial_status","sources"];
    var csv=[columns.map(csvCell).join(",")].concat(rows.map(function(row){return columns.map(function(key){var value=key==="sources"?(row.sources||[]).map(function(s){return s.name+" <"+s.url+">";}).join(" | "):row[key];return csvCell(value);}).join(",");}));
    var blob=new Blob(["\ufeff"+csv.join("\r\n")],{type:"text/csv;charset=utf-8"});var url=URL.createObjectURL(blob);var a=el("a");a.href=url;a.download="cross-strait-events.csv";document.body.appendChild(a);a.click();a.remove();window.setTimeout(function(){URL.revokeObjectURL(url);},1000);
  }
  function mergeArchivedEvents(currentRows, archivedRows) {
    var merged = [];
    var ids = Object.create(null);
    var urls = Object.create(null);
    (currentRows || []).concat(archivedRows || []).forEach(function (row) {
      var id = row && row.id ? String(row.id) : "";
      var sources = row && Array.isArray(row.sources) ? row.sources : [];
      var keys = sources.map(function (source) { return safeUrl(source.url); }).filter(Boolean);
      if ((id && ids[id]) || keys.some(function (key) { return urls[key]; })) return;
      if (id) ids[id] = true;
      keys.forEach(function (key) { urls[key] = true; });
      merged.push(row);
    });
    return merged;
  }
  function loadEventArchive() {
    if (eventArchiveLoaded) return Promise.resolve(eventRows);
    if (eventArchivePromise) return eventArchivePromise;
    var loadingStatus = document.getElementById("event-search-status");
    if (loadingStatus) { loadingStatus.dataset.archiveState = "loading"; loadingStatus.textContent = "正在載入歷史封存資料…"; }
    eventArchivePromise = getJson("data/archive/index.json").then(function (index) {
      var newsMonths = Array.isArray(index.news_months) ? index.news_months : (index.months || []);
      var eventMonths = Array.isArray(index.event_months) ? index.event_months : [];
      var months = Array.from(new Set(newsMonths.concat(eventMonths)));
      return Promise.all(months.map(function (month) {
        return Promise.all([
          newsMonths.indexOf(month) >= 0 ? getJson("data/archive/" + month + "/news.json").catch(function () { return null; }) : Promise.resolve(null),
          eventMonths.indexOf(month) >= 0 ? getJson("data/archive/" + month + "/events.json").catch(function () { return null; }) : Promise.resolve(null)
        ]);
      })).then(function (payloads) {
        var archived = [];
        payloads.forEach(function (pair) {
          (pair[0] && pair[0].data || []).forEach(function (row) {
            archived.push({ id: "arch_" + String(row.url || "").slice(-20), title: row.title, category: row.category, event_date: row.event_date || null, published_at: row.published_at, summary: row.summary, sources: [{ name: row.source, url: row.url, published_at: row.published_at }], evidence_level: "C", verification_status: "封存公開報導，待交叉查證", attribution_status: "未確認", judicial_status: "未提供" });
          });
          (pair[1] && pair[1].data || []).forEach(function (row) { archived.push(row); });
        });
        eventArchiveRows = archived;
        eventArchiveLoaded = true;
        eventRows = mergeArchivedEvents(eventPayload && eventPayload.data || eventRows, eventArchiveRows);
        populateEventFilters();
        var loadedStatus = document.getElementById("event-search-status");
        if (loadedStatus) loadedStatus.dataset.archiveState = "loaded";
        renderEventExplorer();
        renderUnifiedTimeline();
        return eventRows;
      });
    }).catch(function () {
      eventArchivePromise = null;
      var status = document.getElementById("event-search-status");
      if (status) {
        status.dataset.archiveState = "error";
        status.textContent = "歷史封存暫時無法載入；目前顯示已取得的事件資料。 ";
        var retry = el("button", "small-button", "重試載入歷史資料");
        retry.type = "button";
        retry.addEventListener("click", function () { loadEventArchive(); });
        status.appendChild(retry);
      }
      return eventRows;
    });
    return eventArchivePromise;
  }
  function activateEventSearch() {
    if (eventSearchActive) return;
    eventSearchActive = true;
    renderEventExplorer();
    loadEventArchive();
  }

  function frontLink(item, text) {
    var a = el("a", "", text === undefined ? item.title : text);
    a.href = safeUrl(item.url); a.target = "_blank"; a.rel = "noopener noreferrer";
    return a;
  }
  function setupTickerMarquee(ticker) {
    if (!ticker) return;
    var items = Array.prototype.slice.call(ticker.querySelectorAll(".ticker-item"));
    if (!items.length) return;
    var seq = el("div", "ticker-seq");
    items.forEach(function (item) { seq.appendChild(item); });
    ticker.textContent = "";
    var move = el("div", "ticker-move");
    move.appendChild(seq);
    ticker.appendChild(move);
    var clone = seq.cloneNode(true);
    clone.setAttribute("aria-hidden", "true");
    Array.prototype.forEach.call(clone.querySelectorAll("a"), function (a) { a.tabIndex = -1; });
    move.appendChild(clone);
    var token = (ticker._marqueeToken || 0) + 1;
    ticker._marqueeToken = token;
    var lastWidth = 0;
    function measure() {
      if (ticker._marqueeToken !== token || !move.isConnected) return;
      var width = seq.getBoundingClientRect().width;
      if (!width) return;
      if (width <= ticker.clientWidth) {
        clone.style.display = "none";
        move.classList.remove("is-animated");
        lastWidth = width;
        return;
      }
      clone.style.display = "";
      if (Math.abs(width - lastWidth) < 2 && move.classList.contains("is-animated")) return;
      lastWidth = width;
      var seconds = width / 2.7;  // 約2.7px/秒（減少動態由CSS再放慢一倍）
      move.style.setProperty("--ticker-duration", seconds + "s");
      move.classList.add("is-animated");
    }
    function schedule() {
      requestAnimationFrame(function () { requestAnimationFrame(measure); });
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(measure);
    }
    schedule();
    if (window.ResizeObserver && !ticker._marqueeObserver) {
      var resizeTimer = null;
      ticker._marqueeObserver = new ResizeObserver(function () {
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(function () {
          var current = ticker.querySelector(".ticker-move");
          if (current && ticker._marqueeMeasure) ticker._marqueeMeasure();
        }, 150);
      });
      ticker._marqueeObserver.observe(ticker);
    }
    ticker._marqueeMeasure = measure;
    if (!ticker.dataset.marqueePause) {
      ticker.dataset.marqueePause = "1";
      var pause = function () { ticker.classList.add("ticker-paused"); };
      var resume = function () { ticker.classList.remove("ticker-paused"); };
      ticker.addEventListener("touchstart", pause, { passive: true });
      ticker.addEventListener("touchend", resume, { passive: true });
      ticker.addEventListener("touchcancel", resume, { passive: true });
      ticker.addEventListener("pointerdown", pause);
      ticker.addEventListener("pointerup", resume);
      ticker.addEventListener("pointercancel", resume);
    }
  }
  function renderFrontpage(news, plaItems, factchecks, military) {
    var leadHost = document.getElementById("front-lead");
    if (!leadHost) return;
    var dateNode = document.getElementById("masthead-date");
    if (dateNode) {
      var nowTw = new Intl.DateTimeFormat("zh-TW", { timeZone: "Asia/Taipei", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date());
      dateNode.textContent = "台灣時間 " + nowTw + " 更新";
    }
    var lead = (plaItems || []).filter(function (i) { return /共機|軍機|擾台|共艦/.test(i.title); })[0] || (plaItems || [])[0] || news[0];
    if (lead) {
      leadHost.textContent = "";
      var art = el("article", "front-lead");
      if (hasRealImage(lead)) {
        var imgLink = frontLink(lead, ""); imgLink.className = "front-lead-img";
        var img = el("img"); img.src = safeUrl(lead.thumbnail_url); img.alt = "";
        img.loading = "eager"; img.referrerPolicy = "no-referrer";
        var imgCredit = el("span", "img-credit", lead.source || "");
        img.onerror = function () { img.onerror = null; imgLink.remove(); };
        imgLink.appendChild(img); imgLink.appendChild(imgCredit); art.appendChild(imgLink);
      }
      art.appendChild(el("p", "front-kicker", "焦點頭條 · 台海動態"));
      var h = el("h2", "front-lead-title"); h.appendChild(frontLink(lead)); art.appendChild(h);
      appendSummary(art, lead, "front-summary");
      var meta = el("p", "front-meta", (lead.source || "公開來源") + " · " + fmt(lead.published_at).slice(5) + " · ");
      meta.appendChild(frontLink(lead, "原始報導可查證 ↗")); art.appendChild(meta);
      leadHost.appendChild(art);
    }
    var ticker = document.getElementById("front-ticker");
    if (ticker && news.length) {
      ticker.textContent = "";
      news.slice(0, 8).forEach(function (item) {
        var t = frontLink(item, ""); t.className = "ticker-item";
        var tm = el("time", "", fmt(item.published_at).slice(11)); tm.dateTime = item.published_at || "";
        t.appendChild(tm); t.appendChild(document.createTextNode(item.title));
        ticker.appendChild(t);
      });
      setupTickerMarquee(ticker);
    }
    var latest = document.getElementById("front-latest-list");
    if (latest && news.length) {
      latest.textContent = "";
      var todayKey = taipeiDayKey(new Date());
      var picked = news.filter(function (i) { return !lead || i.url !== lead.url; }).slice(0, 4);
      picked.forEach(function (item) {
        var li = el("li", "pick-item");
        li.appendChild(el("span", "pick-bar " + (/統戰|共機|滲透|威脅/.test(item.category || "") ? "bar-threat" : "bar-brand")));
        var box = el("div", "pick-body");
        box.appendChild(el("p", "pick-cat", (item.category || "重點新聞").replace("兩岸公開交流", "台灣與中國交流")));
        var ph = el("h3", "pick-title"); ph.appendChild(frontLink(item)); box.appendChild(ph);
        var d = new Date(item.published_at);
        var label = isNaN(d.getTime()) ? "" : (taipeiDayKey(d) === todayKey ? fmt(item.published_at).slice(11) : fmt(item.published_at, true).slice(5));
        box.appendChild(el("p", "front-meta", (item.source || "公開來源") + " · " + label));
        li.appendChild(box); latest.appendChild(li);
      });
    }
    var strip = document.getElementById("front-data-strip");
    if (strip) {
      var sRows = ((military && military.data) || []).slice().sort(function (a, b) { return String(b.period_end || "").localeCompare(String(a.period_end || "")); });
      var sRow = sRows[0] || {};
      strip.textContent = "";
      strip.appendChild(el("h3", "strip-title", "今日台海動態"));
      var sGrid = el("div", "strip-grid");
      var weekCount = news.filter(function (i) { return Date.now() - new Date(i.published_at).getTime() < 7 * 86400000; }).length;
      var staleDays = sRow.observation_date ? Math.floor((Date.now() - new Date(sRow.observation_date + "T00:00:00+08:00").getTime()) / 86400000) : 99;
      [["共機架次", sRow.aircraft], ["共艦艘次", sRow.ships], ["近7日報導", weekCount], [staleDays > 3 ? "資料延遲" : "資料正常", staleDays > 3 ? staleDays + "天" : "●"]].forEach(function (spec) {
        var cell = el("div", "strip-cell");
        cell.appendChild(el("strong", "", spec[1] == null ? "—" : String(spec[1])));
        cell.appendChild(el("span", "", spec[0]));
        sGrid.appendChild(cell);
      });
      strip.appendChild(sGrid);
      strip.appendChild(el("p", "strip-note", "統計日 " + (sRow.observation_date || "未提供") + " · 越中線／西南空域 " + (sRow.median_line_or_adiz == null ? "—" : sRow.median_line_or_adiz) + " · 公務船 " + (sRow.official_vessels == null ? "—" : sRow.official_vessels) + "。出處：國防部公開公告。架次變化反映中國軍事施壓節奏，須與海空域活動一併判讀。"));
    }
    var cards = document.getElementById("front-cards");
    if (cards) {
      cards.textContent = "";
      [["赴中風險", "旅遊與出差風險", "tag-red"], ["台灣與中國交流", "兩岸公開交流", "tag-blue"], ["統戰政策", "統戰與政策動態", "tag-red"], ["政黨滲透", "台灣政黨與紅色滲透", "tag-blue"], ["經商就業", "經商與就業實況", "tag-green"]].forEach(function (spec) {
        var row = news.filter(function (i) { return i.category === spec[1]; })[0];
        if (!row) return;
        var cardEl = el("article", "front-card");
        cardEl.appendChild(el("span", "front-tag " + spec[2], spec[0]));
        var h3 = el("h3"); h3.appendChild(frontLink(row)); cardEl.appendChild(h3);
        cardEl.appendChild(el("p", "front-meta", (row.source || "") + " · " + fmt(row.published_at).slice(5)));
        cards.appendChild(cardEl);
      });
      var fc = (factchecks && factchecks.data || [])[0];
      if (fc) {
        var fItem = normalize(fc); var fCard = el("article", "front-card");
        fCard.appendChild(el("span", "front-tag tag-green", "事實查核"));
        var fh = el("h3"); fh.appendChild(frontLink(fItem)); fCard.appendChild(fh);
        fCard.appendChild(el("p", "front-meta", (fItem.source || "") + " · " + fmt(fItem.published_at).slice(5)));
        cards.appendChild(fCard);
      }
    }
    var dataGrid = document.getElementById("front-data-grid");
    if (dataGrid) {
      var rows = ((military && military.data) || []).slice().sort(function (a, b) { return String(b.period_end || "").localeCompare(String(a.period_end || "")); });
      var latestRow = rows[0] || {};
      var weekAgo = Date.now() - 7 * 86400000;
      var weekly = news.filter(function (i) { return new Date(i.published_at).getTime() >= weekAgo; });
      dataGrid.textContent = "";
      [["#pla-title", "最新偵獲共機", (latestRow.aircraft == null ? "未提供" : latestRow.aircraft) + " 架次", "逾越中線／相關空域 " + (latestRow.median_line_or_adiz == null ? "未提供" : latestRow.median_line_or_adiz) + " · " + (latestRow.observation_date || "")],
       ["#weekly-digest", "近 7 日收錄報導", weekly.length + " 則", "統戰政策、台灣與中國交流、經商等分類彙整"],
       ["#pretrip-checklist", "赴中行前查核", "12 項清單", "點此開始勾選準備"]].forEach(function (spec) {
        var a = el("a", "front-data-card"); a.href = spec[0];
        a.appendChild(el("span", "", spec[1])); a.appendChild(el("strong", "", spec[2])); a.appendChild(el("small", "", spec[3]));
        dataGrid.appendChild(a);
      });
    }
    var catList = document.getElementById("front-category-list");
    if (catList) {
      var catRows = news.filter(function (i) { return i.category === "統戰與政策動態"; }).slice(0, 5);
      if (catRows.length) {
        catList.textContent = "";
        catRows.forEach(function (item) {
          var row = el("article", "front-row");
          var thumbLink = frontLink(item, ""); thumbLink.className = "front-thumb";
          thumbLink.setAttribute("aria-label", "開啟原始報導：" + item.title);
          if (hasRealImage(item)) {
            var thumb = el("img"); thumb.src = safeUrl(item.thumbnail_url); thumb.alt = ""; thumb.loading = "lazy";
            thumb.referrerPolicy = "no-referrer";
            var thumbCredit = el("span", "img-credit", item.source || "");
            thumb.onerror = function () { thumb.onerror = null; thumbLink.remove(); row.classList.add("text-only"); };
            thumbLink.appendChild(thumb); thumbLink.appendChild(thumbCredit);
            row.appendChild(thumbLink);
          } else {
            row.classList.add("text-only");
            row.appendChild(el("span", "pick-bar bar-threat"));
          }
          var body = el("div"); var h3 = el("h3"); h3.appendChild(frontLink(item)); body.appendChild(h3);
          body.appendChild(el("p", "front-meta", (item.source || "") + " · " + fmt(item.published_at).slice(5)));
          row.appendChild(body); catList.appendChild(row);
        });
      }
    }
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
      optional("data/politician_ranking.json"), optional("data/source_health.json"), optional("data/events.json"),
      optional("data/national_security.json"), optional("data/maritime.json"), Promise.resolve(null),
      optional("data/cybersecurity.json"), optional("data/information_operations.json"), optional("data/military_daily.json")
    ]).then(function (result) {
      lastCheckAt = Date.now();
      updateRefreshStatus();
      if (result[7]) renderSourceHealth(result[7]);
      if(result[8]){eventPayload=result[8];eventRows=mergeArchivedEvents(eventPayload.data||[],eventArchiveLoaded?eventArchiveRows:[]);if(eventSearchActive){populateEventFilters();renderEventExplorer();renderUnifiedTimeline();}}
      renderEventCards("national-security-list",result[9]&&result[9].data,"尚無可驗證國安案件資料；請查看來源狀態與更新時間。 ");
      renderEventCards("maritime-list",result[10]&&result[10].data,"尚無可驗證海上安全資料；請查看來源狀態與更新時間。 ");
      if (eventSearchActive) renderEventExplorer();
      var newsPayload = result[0];
      var updated = String(newsPayload.updated_at || "");
      if (lastUpdatedAt && updated === lastUpdatedAt) return false;
      lastUpdatedAt = updated;
      allNews = uniqueItems(newsPayload.data || []);
      renderNews();
      if (result[14]) plaPayload = result[14];
      if (result[2]) visitsPayload = result[2];
      if (result[5]) factcheckPayload = result[5];
      if (plaPayload) showPla(plaPayload);
      if (result[1]) renderGrid("pla-news", (result[1].data || []).filter(isPlaBoardItem).map(normalize));
      if (visitsPayload) renderGrid("visit-news", (visitsPayload.data || []).map(normalize));
      var verifiedCyber=[];
      [result[12],result[13]].forEach(function(payload){(payload&&payload.data||[]).forEach(function(item){var source=(item.sources||[])[0]||{};verifiedCyber.push(Object.assign({},item,{source:item.source||source.name||"公開來源",url:item.url||source.url||"",published_at:item.published_at||item.event_date||""}));});});
      cyberPayload={data:verifiedCyber};
      renderGrid("cyber-news", verifiedCyber.map(normalize));
      if (result[4] && Array.isArray(result[4].data)) { partyData = result[4].data; partyLoaded = true; }
      if (partyLoaded) renderBars(partyContactFilter);
      renderHeroStats(allNews, plaPayload, partyLoaded ? partyData : null);
      renderSecurityMetrics(plaPayload,eventPayload,visitsPayload,factcheckPayload,result[7]);
      renderWeekly(allNews);
      renderFrontpage(allNews, result[1] ? (result[1].data || []).filter(isPlaBoardItem).map(normalize) : [], factcheckPayload, plaPayload);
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
