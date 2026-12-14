#import "@preview/silver-dev-cv:1.0.2": *

#let data = json("data.json")
#let layout = data.at("layout", default: (:))
#let schema = data.at("schema", default: (:))
#let body-size = layout.at("font_size", default: 10.5) * 1pt
#let leading = layout.at("leading", default: 0.62) * 1em
#let spacing = layout.at("spacing", default: 0.85) * 1em
#let margin-x = layout.at("margin_x", default: 1.55) * 1cm
#let margin-y = layout.at("margin_y", default: 1.35) * 1cm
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

#let contacts = ()
#if has(data.personal.phone) { contacts.push((text: data.personal.phone)) }
#if has(data.personal.email) {
  contacts.push((text: data.personal.email, link: "mailto:" + data.personal.email))
}
#if has(data.personal.linkedin) {
  contacts.push((text: "LinkedIn", link: data.personal.linkedin))
}
#if include-tech-links and has(data.personal.github) {
  contacts.push((text: "GitHub", link: data.personal.github))
}
#if include-tech-links and has(data.personal.portfolio) {
  contacts.push((text: "Portfolio", link: data.personal.portfolio))
}

#show: cv.with(
  font-type: ("Liberation Serif", "DejaVu Serif", "Times New Roman"),
  body-size: body-size,
  margin-x: margin-x,
  margin-y-top: margin-y,
  margin-y-bottom: margin-y,
  leading: leading,
  spacing: spacing,
  continue-header: "false",
  name: data.personal.name,
  address: data.personal.location,
  lastupdated: "false",
  pagecount: "false",
  contacts: contacts,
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
    #section(label-for("summary"), size: body-size)
    #descript(safe(data.summary), size: body-size)
  ] else if sec == "experience" and experiences.len() > 0 [
    #section(label-for("experience"), size: body-size)
    #for (index, role) in experiences.enumerate() [
      #if index > 0 [ #v(0.5em) ]
      #job(
        position: safe(role.title),
        institution: safe(role.company),
        location: safe(role.location),
        date: date-range(role.start, role.end),
        description: [
          #set list(indent: 1.05em, body-indent: 0.55em, spacing: 0.3em)
          #for bullet in role.bullets [
            - #safe(bullet)
          ]
        ],
        size: body-size,
      )
    ]
  ] else if sec == "projects" and projects.len() > 0 [
    #section(label-for("projects"), size: body-size)
    #for (index, item) in projects.enumerate() [
      #if index > 0 [ #v(0.45em) ]
      #project(
        title: [
          #safe(item.name)
          #if has(item.link) [ — #link-label(item.link, "Repo")]
        ],
        date: "",
        description: [
          #if has(item.description) [
            #safe(item.description)
            #linebreak()
          ]
          #if item.technologies.len() > 0 [
            #text(style: "italic")[#safe(item.technologies.join(", "))]
            #linebreak()
            #v(0.12em)
          ]
          #set list(indent: 1.05em, body-indent: 0.55em, spacing: 0.28em)
          #for bullet in item.bullets [
            - #safe(bullet)
          ]
        ],
        size: body-size,
      )
    ]
  ] else if sec == "skills" and skills.len() > 0 [
    #section(label-for("skills"), size: body-size)
    #for group in skills [
      #oneline-title-item(
        title: safe(group.category),
        content: group.items.map(safe).join(", "),
        size: body-size,
      )
    ]
  ] else if sec == "education" and education.len() > 0 [
    #section(label-for("education"), size: body-size)
    #for (index, edu) in education.enumerate() [
      #if index > 0 [ #v(0.55em) ]
      #twoline-item(
        entry1: safe(edu.degree),
        entry2: safe(edu.dates),
        entry3: safe(edu.institution),
        entry4: safe(edu.location),
        size: body-size,
      )
      #if has(edu.details) [
        #descript(safe(edu.details), size: body-size)
      ]
    ]
  ] else if sec == "certifications" and certifications.len() > 0 [
    #section(label-for("certifications"), size: body-size)
    #for certification in certifications [
      #award(
        award: safe(certification.name),
        institution: [
          #safe(certification.issuer)
          #if has(certification.link) [ · #link-label(certification.link, label-for("credential"))]
        ],
        date: safe(certification.date),
        size: body-size,
      )
    ]
  ] else if sec == "languages" and languages.len() > 0 [
    #section(label-for("languages"), size: body-size)
    #for language in languages [
      #oneline-two(
        entry1: safe(language.name),
        entry2: safe(language.level),
        size: body-size,
      )
    ]
  ] else if sec == "references" and references.len() > 0 [
    #section(label-for("references"), size: body-size)
    #for item in references [
      #let parts = ()
      #if has(item.at("role", default: none)) { parts.push(safe(item.role)) }
      #if has(item.at("company", default: none)) { parts.push(safe(item.company)) }
      #if has(item.at("contact", default: none)) { parts.push(safe(item.contact)) }
      #oneline-title-item(
        title: safe(item.name),
        content: parts.join(" · "),
        size: body-size,
      )
    ]
  ]
]

#if include-availability and has(availability-text) [
  #section(label-for("availability"), size: body-size)
  #descript(safe(availability-text), size: body-size)
]
