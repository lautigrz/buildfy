#import "@preview/pro-academic-cv:0.1.1": *

#let data = json("data.json")
#let layout = data.at("layout", default: (:))
#let schema = data.at("schema", default: (:))
#let body-size = layout.at("font_size", default: 9.8) * 1pt
#let leading = layout.at("leading", default: 0.52) * 1em
#let spacing = layout.at("spacing", default: 0.62) * 1em
#let margin-x = layout.at("margin_x", default: 1.35) * 1cm
#let margin-y = layout.at("margin_y", default: 1.05) * 1cm
#let link-color = rgb("#0b4f9c")

#let default-labels = if data.lang == "en" {
  (
    summary: "Summary",
    experience: "Experience",
    projects: "Projects",
    skills: "Skills",
    education: "Education",
    certifications: "Certifications",
    languages: "Languages",
    references: "References",
    availability: "Availability",
    present: "Present",
    credential: "Credential",
  )
} else {
  (
    summary: "Resumen",
    experience: "Experiencia",
    projects: "Proyectos",
    skills: "Habilidades",
    education: "Educación",
    certifications: "Certificaciones",
    languages: "Idiomas",
    references: "Referencias",
    availability: "Disponibilidad",
    present: "Actualidad",
    credential: "Credencial",
  )
}

#let schema-labels = schema.at("labels", default: (:))
#let label-for(key) = schema-labels.at(key, default: default-labels.at(key, default: key))

#let enabled-sections = schema.at(
  "sections",
  default: (
    "summary",
    "experience",
    "projects",
    "skills",
    "education",
    "certifications",
    "languages",
    "references",
  ),
)
#let include-tech-links = schema.at("include_tech_links", default: true)
#let include-availability = schema.at("include_availability", default: false)

#let safe(value) = if value == none { "" } else { str(value) }
#let has(value) = value != none and str(value).trim() != ""

#let link-text(url, fallback) = {
  if not has(url) { "" } else {
    let value = lower(str(url))
    if value.contains("github.") { "GitHub" }
    else if value.contains("gitlab.") { "GitLab" }
    else if value.contains("linkedin.") { "LinkedIn" }
    else { fallback }
  }
}

#let link-label(url, fallback) = link(url)[#text(fill: link-color)[#link-text(url, fallback)]]

#let date-range(start, end) = {
  safe(start) + " – " + if has(end) { safe(end) } else { label-for("present") }
}

#let availability-text = if data.lang == "en" and has(data.personal.at("availability_en", default: none)) {
  data.personal.at("availability_en")
} else {
  data.personal.at("availability", default: none)
}

#let primary-parts = ()
#if has(data.personal.phone) { primary-parts.push([#safe(data.personal.phone)]) }
#if has(data.personal.email) {
  primary-parts.push([#link("mailto:" + safe(data.personal.email))[#safe(data.personal.email)]])
}

#let secondary-parts = ()
#if has(data.personal.linkedin) {
  secondary-parts.push([#link(safe(data.personal.linkedin))[LinkedIn]])
}
#if include-tech-links and has(data.personal.github) {
  secondary-parts.push([#link(safe(data.personal.github))[GitHub]])
}
#if include-tech-links and has(data.personal.portfolio) {
  secondary-parts.push([#link(safe(data.personal.portfolio))[Portfolio]])
}

#show: resume.with(
  margin: (left: margin-x, right: margin-x, top: margin-y, bottom: margin-y),
  font-settings: (
    font-family: ("Palatino", "Palatino Linotype", "Libertinus Serif", "Georgia", "Times New Roman"),
    font-size: body-size,
    author-font-size: body-size * 2.0,
    lang: data.lang,
  ),
  par-settings: (
    leading: leading,
    spacing: spacing * 0.65,
  ),
  list-settings: (
    bullet-list-spacing: spacing * 0.42,
    numbered-list-spacing: spacing * 0.42,
  ),
  heading-settings: (
    above-spacing: 0.85em,
    below-spacing: 0.4em,
    section-title-size: 1.08em,
    section-title-weight: "semibold",
    section-note-size: 0.8em,
    section-note-weight: "light",
    section-line-above-spacing: -0.75em,
    line-length: 100%,
    line-stroke: 0.04em + black,
  ),
  author-info: (
    name: safe(data.personal.name),
    primary-info: primary-parts.join("  |  "),
    secondary-info: secondary-parts.join("  |  "),
    tertiary-info: safe(data.personal.location),
  ),
  author-position: center,
)

#show link: set text(fill: link-color)

#let experiences = data.at("experience", default: ())
#let projects = data.at("projects", default: ())
#let skills = data.at("skills", default: ())
#let education = data.at("education", default: ())
#let certifications = data.at("certifications", default: ())
#let languages = data.at("languages", default: ())
#let references = data.at("references", default: ())

#for sec in enabled-sections [
  #if sec == "summary" and has(data.at("summary", default: "")) [
    == #label-for("summary")
    #safe(data.summary)
  ] else if sec == "experience" and experiences.len() > 0 [
    == #label-for("experience")
    #r2c2-entry-list(
      spacing: spacing * 0.7,
      ..experiences.map(role => (
        entry-header-args: (
          top-left: [#safe(role.company)],
          top-right: [#date-range(role.start, role.end)],
          bottom-left: [#safe(role.title)],
          bottom-right: [#safe(role.location)],
        ),
        list-args: (spacing: spacing * 0.35),
        list-items: role.bullets.map(b => [#safe(b)]),
      )),
    )
  ] else if sec == "projects" and projects.len() > 0 [
    == #label-for("projects")
    #r2c2-entry-list(
      spacing: spacing * 0.6,
      ..projects.map(item => (
        entry-header-args: (
          top-left: [#safe(item.name)#if has(item.description) [: #safe(item.description)]],
          top-right: if has(item.link) { [#link-label(item.link, "Repo")] } else { [] },
          bottom-left: if item.technologies.len() > 0 { [#safe(item.technologies.join(", "))] } else { [] },
          bottom-right: [],
        ),
        list-args: (spacing: spacing * 0.35),
        list-items: item.bullets.map(b => [#safe(b)]),
      )),
    )
  ] else if sec == "skills" and skills.len() > 0 [
    == #label-for("skills")
    #multi-line-list(
      list-args: (spacing: spacing * 0.35),
      ..skills.map(group => single-line-entry(
        safe(group.category) + ":",
        [#group.items.map(safe).join(", ")],
        [],
      )),
    )
  ] else if sec == "education" and education.len() > 0 [
    == #label-for("education")
    #r2c2-entry-list(
      spacing: spacing * 0.55,
      ..education.map(edu-item => (
        entry-header-args: (
          top-left: [#safe(edu-item.institution)],
          top-right: [#safe(edu-item.dates)],
          bottom-left: [#safe(edu-item.degree)],
          bottom-right: [#safe(edu-item.location)],
        ),
        list-args: (spacing: spacing * 0.3),
        list-items: if has(edu-item.details) { ([#safe(edu-item.details)],) } else { () },
      )),
    )
  ] else if sec == "certifications" and certifications.len() > 0 [
    == #label-for("certifications")
    #multi-line-list(
      list-args: (spacing: spacing * 0.35),
      ..certifications.map(cert => single-line-entry(
        safe(cert.name),
        [
          #if has(cert.issuer) [— #safe(cert.issuer)]
          #if has(cert.link) [ · #link-label(cert.link, label-for("credential"))]
        ],
        safe(cert.date),
      )),
    )
  ] else if sec == "languages" and languages.len() > 0 [
    == #label-for("languages")
    #multi-line-list(
      list-args: (spacing: spacing * 0.3),
      ..languages.map(lang-item => single-line-entry(
        safe(lang-item.name) + ":",
        [#safe(lang-item.level)],
        [],
      )),
    )
  ] else if sec == "references" and references.len() > 0 [
    == #label-for("references")
    #multi-line-list(
      list-args: (spacing: spacing * 0.35),
      ..references.map(item => {
        let parts = ()
        if has(item.at("role", default: none)) { parts.push(safe(item.role)) }
        if has(item.at("company", default: none)) { parts.push(safe(item.company)) }
        if has(item.at("contact", default: none)) { parts.push(safe(item.contact)) }
        single-line-entry(safe(item.name) + ":", [#parts.join(" · ")], [])
      }),
    )
  ]
]

#if include-availability and has(availability-text) [
  == #label-for("availability")
  #safe(availability-text)
]
