(() => {
  "use strict";

  const MAX_DESCRIPTION_CHARS = 16000;
  const MIN_SELECTION_CHARS = 40;
  const MIN_DESCRIPTION_CHARS = 40;

  const JOB_BOARD_PATTERNS = [
    /(^|\.)linkedin\.com$/i,
    /(^|\.)computrabajo\.[a-z.]+$/i,
    /(^|\.)bumeran\.[a-z.]+$/i,
    /(^|\.)zonajobs\.[a-z.]+$/i,
    /(^|\.)indeed\.[a-z.]+$/i,
    /(^|\.)glassdoor\.[a-z.]+$/i,
  ];

  function isJobBoardHost(hostname) {
    if (!hostname) return false;
    const host = hostname.toLowerCase();
    return JOB_BOARD_PATTERNS.some((pattern) => pattern.test(host));
  }

  function cleanInline(value) {
    if (!value || typeof value !== "string") return "";
    return value.replace(/\s+/g, " ").trim();
  }

  function cleanMultiline(value) {
    if (!value || typeof value !== "string") return "";
    const normalized = value
      .replace(/\r\n?/g, "\n")
      .replace(/\u00A0/g, " ")
      .replace(/[ \t]+\n/g, "\n")
      .replace(/\n[ \t]+/g, "\n")
      .replace(/[ \t]{2,}/g, " ")
      .replace(/\n{3,}/g, "\n\n")
      .trim();
    return truncateCleanly(normalized, MAX_DESCRIPTION_CHARS);
  }

  function truncateCleanly(text, maxChars) {
    if (!text || text.length <= maxChars) return text;
    const slice = text.slice(0, maxChars);
    const lastBreak = Math.max(slice.lastIndexOf("\n"), slice.lastIndexOf(". "), slice.lastIndexOf(" "));
    if (lastBreak > maxChars * 0.8) {
      return slice.slice(0, lastBreak).trim();
    }
    return slice.trim();
  }

  function sanitizeCompanyUrl(rawUrl) {
    if (!rawUrl || typeof rawUrl !== "string") return "";
    const trimmed = rawUrl.trim();
    if (!trimmed) return "";
    try {
      const parsed = new URL(trimmed, window.location.origin);
      if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
        return "";
      }
      if (isJobBoardHost(parsed.hostname)) {
        return "";
      }
      return parsed.href;
    } catch {
      return "";
    }
  }

  function htmlToPlainText(rawHtml) {
    if (!rawHtml || typeof rawHtml !== "string") return "";
    if (!/[<>]/.test(rawHtml)) {
      return cleanMultiline(rawHtml);
    }
    try {
      const parser = new DOMParser();
      const doc = parser.parseFromString(rawHtml, "text/html");
      doc.querySelectorAll("script, style, noscript, svg, template").forEach((el) => el.remove());
      doc.querySelectorAll("br").forEach((el) => el.replaceWith("\n"));
      doc.querySelectorAll("li").forEach((el) => {
        el.prepend("• ");
        el.append("\n");
      });
      doc.querySelectorAll("p, div, section, article, h1, h2, h3, h4, h5, h6, ul, ol, tr").forEach((el) => {
        el.append("\n");
      });
      return cleanMultiline(doc.body ? doc.body.textContent || "" : rawHtml);
    } catch {
      return cleanMultiline(rawHtml.replace(/<[^>]+>/g, " "));
    }
  }

  function getElementText(el, multiline) {
    if (!el) return "";
    const raw = typeof el.innerText === "string" && el.innerText.trim()
      ? el.innerText
      : el.textContent || "";
    return multiline ? cleanMultiline(raw) : cleanInline(raw);
  }

  function queryFirstText(selectors, multiline = false, root = document) {
    for (const selector of selectors) {
      try {
        const nodes = root.querySelectorAll(selector);
        for (const node of nodes) {
          const text = getElementText(node, multiline);
          if (text) return text;
        }
      } catch {
        // Ignore invalid selector on edge DOMs
      }
    }
    return "";
  }

  function queryLongestText(selectors, minLength = 20, root = document) {
    let best = "";
    for (const selector of selectors) {
      try {
        const nodes = root.querySelectorAll(selector);
        for (const node of nodes) {
          const text = getElementText(node, true);
          if (text.length >= minLength && text.length > best.length) {
            best = text;
          }
        }
      } catch {
        // Ignore invalid selector
      }
    }
    return best;
  }

  function queryMetaContent(selectors) {
    for (const selector of selectors) {
      try {
        const el = document.querySelector(selector);
        const content = el ? cleanInline(el.getAttribute("content") || "") : "";
        if (content) return content;
      } catch {
        // Ignore invalid selector
      }
    }
    return "";
  }

  function isJobPostingType(typeField) {
    if (!typeField) return false;
    if (typeof typeField === "string") {
      return typeField.toLowerCase() === "jobposting";
    }
    if (Array.isArray(typeField)) {
      return typeField.some((item) => typeof item === "string" && item.toLowerCase() === "jobposting");
    }
    return false;
  }

  function findJobPostingNode(value) {
    if (!value || typeof value !== "object") return null;
    if (Array.isArray(value)) {
      for (const item of value) {
        const found = findJobPostingNode(item);
        if (found) return found;
      }
      return null;
    }
    if (isJobPostingType(value["@type"])) {
      return value;
    }
    if (Array.isArray(value["@graph"])) {
      const found = findJobPostingNode(value["@graph"]);
      if (found) return found;
    }
    for (const key of Object.keys(value)) {
      if (key === "@context" || key === "@type") continue;
      const child = value[key];
      if (child && typeof child === "object") {
        const found = findJobPostingNode(child);
        if (found) return found;
      }
    }
    return null;
  }

  function formatJsonLdLocation(node) {
    if (!node) return "";
    const parts = [];
    const locations = Array.isArray(node.jobLocation)
      ? node.jobLocation
      : node.jobLocation
        ? [node.jobLocation]
        : [];

    for (const loc of locations) {
      if (!loc) continue;
      if (typeof loc === "string") {
        const cleaned = cleanInline(loc);
        if (cleaned) parts.push(cleaned);
        continue;
      }
      const addr = loc.address;
      if (typeof addr === "string") {
        const cleaned = cleanInline(addr);
        if (cleaned) parts.push(cleaned);
      } else if (addr && typeof addr === "object") {
        const segments = [
          addr.addressLocality,
          addr.addressRegion,
          typeof addr.addressCountry === "string"
            ? addr.addressCountry
            : addr.addressCountry && addr.addressCountry.name,
        ]
          .map(cleanInline)
          .filter(Boolean);
        if (segments.length) {
          parts.push(segments.join(", "));
        }
      } else if (loc.name) {
        const cleaned = cleanInline(loc.name);
        if (cleaned) parts.push(cleaned);
      }
    }

    if (node.jobLocationType && String(node.jobLocationType).toUpperCase().includes("TELECOMMUTE")) {
      if (!parts.some((p) => /remot/i.test(p))) {
        parts.push("Remoto");
      }
    }

    return Array.from(new Set(parts)).join(" / ");
  }

  function extractJsonLd() {
    const scripts = document.querySelectorAll('script[type="application/ld+json"]');
    for (const script of scripts) {
      const raw = (script.textContent || "").trim();
      if (!raw) continue;
      try {
        const parsed = JSON.parse(raw);
        const posting = findJobPostingNode(parsed);
        if (!posting) continue;

        const org = posting.hiringOrganization;
        let company = "";
        let companyUrl = "";
        if (typeof org === "string") {
          company = cleanInline(org);
        } else if (org && typeof org === "object") {
          company = cleanInline(org.name || "");
          companyUrl = sanitizeCompanyUrl(org.sameAs || org.url || "");
        }

        const title = cleanInline(posting.title || posting.name || "");
        const location = formatJsonLdLocation(posting);
        const description = htmlToPlainText(posting.description || "");

        if (title || description) {
          return {
            title,
            company,
            company_url: companyUrl,
            location,
            description,
          };
        }
      } catch {
        // Skip malformed JSON-LD blocks
      }
    }
    return null;
  }

  function detectPortal(hostname) {
    const host = (hostname || "").toLowerCase();
    if (/(^|\.)linkedin\.com$/.test(host)) {
      return { id: "linkedin", label: "LinkedIn" };
    }
    if (/(^|\.)computrabajo\.[a-z.]+$/.test(host)) {
      return { id: "computrabajo", label: "Computrabajo" };
    }
    if (/(^|\.)bumeran\.[a-z.]+$/.test(host)) {
      return { id: "bumeran", label: "Bumeran" };
    }
    if (/(^|\.)zonajobs\.[a-z.]+$/.test(host)) {
      return { id: "zonajobs", label: "ZonaJobs" };
    }
    if (/(^|\.)indeed\.[a-z.]+$/.test(host)) {
      return { id: "indeed", label: "Indeed" };
    }
    return null;
  }

  function extractLinkedIn() {
    const title = queryFirstText([
      ".job-details-jobs-unified-top-card__job-title h1",
      ".job-details-jobs-unified-top-card__job-title",
      ".jobs-unified-top-card__job-title",
      ".top-card-layout__title",
      "h1.t-24",
      "h1",
    ]);

    const company = queryFirstText([
      ".job-details-jobs-unified-top-card__company-name a",
      ".job-details-jobs-unified-top-card__company-name",
      ".jobs-unified-top-card__company-name a",
      ".jobs-unified-top-card__company-name",
      ".topcard__org-name-link",
      ".topcard__flavor a",
    ]);

    let location = queryFirstText([
      ".job-details-jobs-unified-top-card__primary-description-container .tvm__text--low-emphasis",
      ".job-details-jobs-unified-top-card__primary-description-container",
      ".jobs-unified-top-card__bullet",
      ".topcard__flavor--bullet",
    ]);
    if (location.includes("·")) {
      location = cleanInline(location.split("·")[0]);
    }

    const description = queryLongestText([
      "#job-details",
      ".jobs-description__content",
      ".jobs-description-content__text",
      ".show-more-less-html__markup",
      ".description__text",
    ], MIN_DESCRIPTION_CHARS);

    return {
      title,
      company,
      company_url: "",
      location,
      description,
    };
  }

  function extractComputrabajo() {
    const title = queryFirstText([
      "h1.fwB",
      "h1[class*='title']",
      "h1",
    ]);

    const company = queryFirstText([
      '[data-testid="company-name"]',
      ".info_company a",
      ".info_company",
      '.box_detail a[href*="/empresas/"]',
      ".box_detail a",
      "a[data-offers-grid-detail-company-link]",
    ]);

    const location = queryFirstText([
      '[data-testid="job-location"]',
      ".info_company + p",
      ".box_detail .fs16.fc_aux",
      ".fs16.mb5",
      '[class*="location"]',
    ]);

    const description = queryLongestText([
      ".box_detail [div_offer]",
      "[div_offer]",
      ".box_detail div.fs16",
      ".box_detail",
      "div.fs16",
      "article",
    ], MIN_DESCRIPTION_CHARS);

    return {
      title,
      company,
      company_url: "",
      location,
      description,
    };
  }

  function extractNaventPortal() {
    const title = queryFirstText([
      "h1",
      '[class*="Titulo"]',
      '[class*="Title"]',
    ]);

    const company = queryFirstText([
      '[data-testid*="company"]',
      '[class*="Empresa"] a',
      '[class*="Empresa"]',
      '[class*="empresa"] a',
      '[class*="empresa"]',
      '[class*="Company"]',
      'a[href*="/empleos-empresa-"]',
      "h1 + div a",
      "h1 + span",
    ]);

    const location = queryFirstText([
      '[data-testid*="location"]',
      '[class*="Ubicacion"]',
      '[class*="ubicacion"]',
      '[class*="Location"]',
      '[class*="Lugar"]',
    ]);

    const description = queryLongestText([
      "#ficha-detalle",
      '[class*="Descripcion"]',
      '[class*="descripcion"]',
      '[class*="Description"]',
      "article",
      "main",
    ], MIN_DESCRIPTION_CHARS);

    return {
      title,
      company,
      company_url: "",
      location,
      description,
    };
  }

  function extractIndeed() {
    const title = queryFirstText([
      "h1.jobsearch-JobInfoHeader-title",
      '[data-testid="jobsearch-JobInfoHeader-title"]',
      "h1",
    ]);

    const company = queryFirstText([
      '[data-testid="inlineHeader-companyName"] a',
      '[data-testid="inlineHeader-companyName"]',
      '[data-company-name="true"]',
      ".jobsearch-InlineCompanyRating-companyHeader",
    ]);

    const location = queryFirstText([
      '[data-testid="inlineHeader-companyLocation"]',
      '[data-testid="job-location"]',
      ".jobsearch-JobInfoHeader-subtitle > div:nth-child(2)",
    ]);

    const description = queryLongestText([
      "#jobDescriptionText",
      ".jobsearch-jobDescriptionText",
    ], MIN_DESCRIPTION_CHARS);

    return {
      title,
      company,
      company_url: "",
      location,
      description,
    };
  }

  function extractPortalData(portalId) {
    switch (portalId) {
      case "linkedin":
        return extractLinkedIn();
      case "computrabajo":
        return extractComputrabajo();
      case "bumeran":
      case "zonajobs":
        return extractNaventPortal();
      case "indeed":
        return extractIndeed();
      default:
        return null;
    }
  }

  function extractDomFallback() {
    const title =
      queryFirstText(["h1"]) ||
      queryMetaContent(['meta[property="og:title"]', 'meta[name="twitter:title"]']) ||
      cleanInline(document.title || "");

    const siteName = queryMetaContent(['meta[property="og:site_name"]']);
    const company = !isJobBoardHost(window.location.hostname) ? siteName : "";
    const companyUrl = sanitizeCompanyUrl(window.location.origin);

    let description = queryLongestText(
      ["main", "article", '[role="main"]', "#main", ".main-content", ".job-description"],
      MIN_DESCRIPTION_CHARS
    );

    if (!description && document.body) {
      description = cleanMultiline(document.body.innerText || "");
    }

    return {
      title,
      company,
      company_url: companyUrl,
      location: "",
      description,
    };
  }

  function mergePreferred(primary, secondary) {
    const a = primary || {};
    const b = secondary || {};
    return {
      title: a.title || b.title || "",
      company: a.company || b.company || "",
      company_url: sanitizeCompanyUrl(a.company_url || b.company_url || ""),
      location: a.location || b.location || "",
      description: a.description || b.description || "",
    };
  }

  const sourceUrl = window.location.href;
  const detectedPortal = detectPortal(window.location.hostname);
  const jsonLd = extractJsonLd();
  const portalData = detectedPortal ? extractPortalData(detectedPortal.id) : null;
  const fallbackMeta = {
    title:
      queryFirstText(["h1"]) ||
      queryMetaContent(['meta[property="og:title"]']) ||
      cleanInline(document.title || ""),
    company: !isJobBoardHost(window.location.hostname)
      ? queryMetaContent(['meta[property="og:site_name"]'])
      : "",
    company_url: sanitizeCompanyUrl(window.location.origin),
    location: "",
    description: "",
  };

  // 1. Prioritize user text selection when >= 40 chars
  const selectionText = cleanMultiline(
    window.getSelection ? String(window.getSelection().toString() || "") : ""
  );
  if (selectionText.length >= MIN_SELECTION_CHARS) {
    const meta = mergePreferred(mergePreferred(portalData, jsonLd), fallbackMeta);
    return {
      ok: true,
      portal: detectedPortal ? detectedPortal.id : "selection",
      portal_label: detectedPortal ? detectedPortal.label : "Selección",
      title: meta.title,
      company: meta.company,
      company_url: sanitizeCompanyUrl(meta.company_url),
      location: meta.location,
      description: selectionText,
      source_url: sourceUrl,
      used_selection: true,
      extraction_method: "selection",
    };
  }

  // 2. Dedicated portal DOM extractor (enriched with JSON-LD when helpful)
  if (detectedPortal && portalData && portalData.description.length >= MIN_DESCRIPTION_CHARS) {
    const merged = mergePreferred(portalData, jsonLd);
    return {
      ok: true,
      portal: detectedPortal.id,
      portal_label: detectedPortal.label,
      title: merged.title || fallbackMeta.title,
      company: merged.company,
      company_url: sanitizeCompanyUrl(merged.company_url),
      location: merged.location,
      description: cleanMultiline(merged.description),
      source_url: sourceUrl,
      used_selection: false,
      extraction_method: "portal-dom",
    };
  }

  // 3. JSON-LD JobPosting fallback (works on career pages and portals whose DOM changed)
  if (jsonLd && (jsonLd.description.length >= MIN_DESCRIPTION_CHARS || jsonLd.title)) {
    const merged = mergePreferred(jsonLd, mergePreferred(portalData, fallbackMeta));
    const hasDescription = merged.description.length >= MIN_DESCRIPTION_CHARS;
    if (hasDescription) {
      return {
        ok: true,
        portal: detectedPortal ? detectedPortal.id : "json-ld",
        portal_label: detectedPortal ? detectedPortal.label : "JSON-LD",
        title: merged.title,
        company: merged.company,
        company_url: sanitizeCompanyUrl(merged.company_url),
        location: merged.location,
        description: cleanMultiline(merged.description),
        source_url: sourceUrl,
        used_selection: false,
        extraction_method: "json-ld",
      };
    }
  }

  // 4. Universal DOM fallback
  const domFallback = mergePreferred(mergePreferred(portalData, jsonLd), extractDomFallback());
  const finalDescription = cleanMultiline(domFallback.description);
  return {
    ok: finalDescription.length >= 25,
    portal: detectedPortal ? detectedPortal.id : "web",
    portal_label: detectedPortal ? detectedPortal.label : "Web",
    title: domFallback.title,
    company: domFallback.company,
    company_url: sanitizeCompanyUrl(domFallback.company_url),
    location: domFallback.location,
    description: finalDescription,
    source_url: sourceUrl,
    used_selection: false,
    extraction_method: "dom-fallback",
  };
})();
