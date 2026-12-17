#import "@preview/rendercv:0.3.0": *

#let data = json("data.json")
#let layout = data.at("layout", default: (:))
#let schema = data.at("schema", default: (:))
#let body-size = layout.at("font_size", default: 10.0) * 1pt
#let leading = layout.at("leading", default: 0.56) * 1em
#let spacing = layout.at("spacing", default: 0.72) * 1em
#let margin-x = layout.at("margin_x", default: 1.45) * 1cm
#let margin-y = layout.at("margin_y", default: 1.15) * 1cm
#let accent = rgb("#004f90")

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

#let link-label(url, fallback) = link(url, icon: false, if-underline: false, if-color: true)[#link-text(url, fallback)]

#let date-range(start, end) = {
  safe(start) + " – " + if has(end) { safe(end) } else { label-for("present") }
}

#let availability-text = if data.lang == "en" and has(data.personal.at("availability_en", default: none)) {
  data.personal.at("availability_en")
} else {
  data.personal.at("availability", default: none)
}

#let rendercv-serif = ("XCharter", "Libertinus Serif", "New Computer Modern", "Georgia")

#show: rendercv.with(
  name: safe(data.personal.name),
  title: safe(data.personal.name),
  locale-catalog-language: data.lang,
  page-size: "a4",
  page-top-margin: margin-y,
  page-bottom-margin: margin-y,
  page-left-margin: margin-x,
  page-right-margin: margin-x,
  page-show-footer: false,
  page-show-top-note: false,
  colors-body: rgb(0, 0, 0),
  colors-name: accent,
  colors-headline: accent,
  colors-connections: rgb(30, 41, 59),
  colors-section-titles: accent,
  colors-links: accent,
  typography-line-spacing: leading,
  typography-alignment: "justified",
  typography-date-and-location-column-alignment: right,
  typography-font-family-body: rendercv-serif,
  typography-font-family-name: rendercv-serif,
  typography-font-family-headline: rendercv-serif,
  typography-font-family-connections: rendercv-serif,
  typography-font-family-section-titles: rendercv-serif,
  typography-font-size-body: body-size,
  typography-font-size-name: body-size * 2.1,
  typography-font-size-headline: body-size,
  typography-font-size-connections: body-size * 0.92,
  typography-font-size-section-titles: body-size * 1.18,
  typography-bold-name: true,
  typography-bold-section-titles: true,
  links-underline: false,
  links-show-external-link-icon: false,
  header-alignment: center,
  header-space-below-name: 0.25cm,
  header-space-below-connections: 0.35cm,
  header-connections-show-icons: false,
  header-connections-separator: "|",
  header-connections-space-between-connections: 0.35cm,
  section-titles-type: "with_full_line",
  section-titles-line-thickness: 0.6pt,
  section-titles-space-above: 0.32cm,
  section-titles-space-below: 0.22cm,
  sections-space-between-text-based-entries: 0.22cm,
  sections-space-between-regular-entries: spacing * 0.45,
  entries-date-and-location-width: 5.8cm,
  entries-side-space: 0cm,
  entries-highlights-space-above: 0.08cm,
  entries-highlights-space-between-items: 0.06cm,
  entries-highlights-space-between-bullet-and-text: 0.35em,
)

#let conn-items = ()
#if has(data.personal.location) { conn-items.push([#safe(data.personal.location)]) }
#if has(data.personal.phone) { conn-items.push([#safe(data.personal.phone)]) }
#if has(data.personal.email) {
  conn-items.push([#link("mailto:" + safe(data.personal.email), icon: false, if-underline: false, if-color: true)[#safe(data.personal.email)]])
}
#if has(data.personal.linkedin) {
  conn-items.push([#link(safe(data.personal.linkedin), icon: false, if-underline: false, if-color: true)[LinkedIn]])
}
#if include-tech-links and has(data.personal.github) {
  conn-items.push([#link(safe(data.personal.github), icon: false, if-underline: false, if-color: true)[GitHub]])
}
#if include-tech-links and has(data.personal.portfolio) {
  conn-items.push([#link(safe(data.personal.portfolio), icon: false, if-underline: false, if-color: true)[Portfolio]])
}

= #safe(data.personal.name)

#connections(..conn-items)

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
    #for role in experiences [
      #regular-entry(
        [
          #strong[#safe(role.title)], #safe(role.company)
        ],
        [
          #date-range(role.start, role.end)
          #if has(role.location) [ \ #emph[#safe(role.location)]]
        ],
        main-column-second-row: [
          #for bullet in role.bullets [
            - #safe(bullet)
          ]
        ],
      )
    ]
  ] else if sec == "projects" and projects.len() > 0 [
    == #label-for("projects")
    #for item in projects [
      #regular-entry(
        [
          #strong[#safe(item.name)]
          #if has(item.link) [ — #link-label(item.link, "Repo")]
        ],
        [
          #if item.technologies.len() > 0 [
            #set par(justify: false)
            #emph[#safe(item.technologies.join(", "))]
          ]
        ],
        main-column-second-row: [
          #if has(item.description) [
            #summary[#safe(item.description)]
          ]
          #for bullet in item.bullets [
            - #safe(bullet)
          ]
        ],
      )
    ]
  ] else if sec == "skills" and skills.len() > 0 [
    == #label-for("skills")
    #for (idx, group) in skills.enumerate() [
      #block(below: if idx < skills.len() - 1 { 0.18cm } else { 0pt })[
        #strong[#safe(group.category):]#h(0.3em)#group.items.map(safe).join(", ")
      ]
    ]
  ] else if sec == "education" and education.len() > 0 [
    == #label-for("education")
    #for edu-item in education [
      #education-entry(
        [
          #strong[#safe(edu-item.degree)], #safe(edu-item.institution)
        ],
        [
          #safe(edu-item.dates)
          #if has(edu-item.location) [ \ #emph[#safe(edu-item.location)]]
        ],
        main-column-second-row: if has(edu-item.details) [
          #summary[#safe(edu-item.details)]
        ] else { none },
      )
    ]
  ] else if sec == "certifications" and certifications.len() > 0 [
    == #label-for("certifications")
    #for certification in certifications [
      #regular-entry(
        [
          #strong[#safe(certification.name)]
          #if has(certification.issuer) [, #safe(certification.issuer)]
          #if has(certification.link) [ · #link-label(certification.link, label-for("credential"))]
        ],
        [
          #safe(certification.date)
        ],
      )
    ]
  ] else if sec == "languages" and languages.len() > 0 [
    == #label-for("languages")
    #for (idx, language) in languages.enumerate() [
      #block(below: if idx < languages.len() - 1 { 0.16cm } else { 0pt })[
        #strong[#safe(language.name):]#h(0.3em)#safe(language.level)
      ]
    ]
  ] else if sec == "references" and references.len() > 0 [
    == #label-for("references")
    #for (idx, item) in references.enumerate() [
      #let parts = ()
      #if has(item.at("role", default: none)) { parts.push(safe(item.role)) }
      #if has(item.at("company", default: none)) { parts.push(safe(item.company)) }
      #if has(item.at("contact", default: none)) { parts.push(safe(item.contact)) }
      #block(below: if idx < references.len() - 1 { 0.16cm } else { 0pt })[
        #strong[#safe(item.name):]#h(0.3em)#parts.join(" · ")
      ]
    ]
  ]
]

#if include-availability and has(availability-text) [
  == #label-for("availability")
  #safe(availability-text)
]
