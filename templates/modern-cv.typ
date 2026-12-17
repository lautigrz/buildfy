#import "@preview/modern-cv:0.10.0": *

#let data = json("data.json")
#let layout = data.at("layout", default: (:))
#let schema = data.at("schema", default: (:))
#let body-size = layout.at("font_size", default: 9.8) * 1pt
#let leading = layout.at("leading", default: 0.55) * 1em
#let spacing = layout.at("spacing", default: 0.65) * 1em
#let margin-x = layout.at("margin_x", default: 1.35) * 1cm
#let margin-y = layout.at("margin_y", default: 1.05) * 1cm
#let accent-color = rgb("#1e40af")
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

// Split full name into firstname and lastname for modern-cv
#let full-name = safe(data.personal.name).trim()
#let name-parts = if full-name == "" { ("",) } else { full-name.split(" ") }
#let first-name = if name-parts.len() > 1 {
  name-parts.slice(0, name-parts.len() - 1).join(" ")
} else {
  name-parts.at(0)
}
#let last-name = if name-parts.len() > 1 {
  name-parts.last()
} else {
  ""
}

// Use `custom` contact items without Font Awesome icons to keep text clean for ATS.
#let custom-contacts = ()
#if has(data.personal.phone) {
  custom-contacts.push((text: safe(data.personal.phone), link: "tel:" + safe(data.personal.phone)))
}
#if has(data.personal.email) {
  custom-contacts.push((text: safe(data.personal.email), link: "mailto:" + safe(data.personal.email)))
}
#if has(data.personal.linkedin) {
  custom-contacts.push((text: "LinkedIn", link: safe(data.personal.linkedin)))
}
#if include-tech-links and has(data.personal.github) {
  custom-contacts.push((text: "GitHub", link: safe(data.personal.github)))
}
#if include-tech-links and has(data.personal.portfolio) {
  custom-contacts.push((text: "Portfolio", link: safe(data.personal.portfolio)))
}

#let author-dict = (
  firstname: first-name,
  lastname: last-name,
  positions: (),
  custom: custom-contacts,
)
#if has(data.personal.location) {
  author-dict.insert("address", safe(data.personal.location))
}

#let body-sans = ("Source Sans 3", "Source Sans Pro", "Segoe UI", "Liberation Sans", "Arial")
#let header-sans = ("Roboto", "Source Sans 3", "Segoe UI", "Liberation Sans", "Arial")

#show: resume.with(
  author: author-dict,
  profile-picture: none,
  accent-color: accent-color,
  colored-headers: true,
  show-footer: false,
  show-address-icon: false,
  use-smallcaps: false,
  language: data.lang,
  font: body-sans,
  header-font: header-sans,
  paper-size: "a4",
  contact-items-separator: box[#h(4pt)#text("·")#h(4pt)],
  contact-items-inset: (:),
)

#set text(size: body-size)
#set par(leading: leading, spacing: spacing * 0.6, justify: true)
#show link: set text(fill: link-color)

// Compact section heading sizing so single-page layout stays crisp
#show heading.where(level: 1): it => block(above: 0.7em, below: 0.35em, sticky: true)[
  #set text(size: body-size * 1.25, weight: "bold", fill: accent-color)
  #it.body
  #h(0.4em)
  #box(width: 1fr, line(length: 100%, stroke: 0.7pt + accent-color))
]

#let experiences = data.at("experience", default: ())
#let projects = data.at("projects", default: ())
#let skills = data.at("skills", default: ())
#let education = data.at("education", default: ())
#let certifications = data.at("certifications", default: ())
#let languages = data.at("languages", default: ())
#let references = data.at("references", default: ())

#for sec in enabled-sections [
  #if sec == "summary" and has(data.at("summary", default: "")) [
    = #label-for("summary")
    #block(above: 0.2em, below: 0.3em)[#safe(data.summary)]
  ] else if sec == "experience" and experiences.len() > 0 [
    = #label-for("experience")
    #for (index, role) in experiences.enumerate() [
      #if index > 0 [ #v(-0.2em) ]
      #resume-entry(
        title: safe(role.title),
        location: safe(role.location),
        date: date-range(role.start, role.end),
        description: safe(role.company),
      )
      #resume-item[
        #set text(size: body-size)
        #set list(indent: 0.8em, body-indent: 0.45em, spacing: spacing * 0.3)
        #for bullet in role.bullets [
          - #safe(bullet)
        ]
      ]
    ]
  ] else if sec == "projects" and projects.len() > 0 [
    = #label-for("projects")
    #for (index, item) in projects.enumerate() [
      #if index > 0 [ #v(-0.2em) ]
      #resume-entry(
        title: [
          #safe(item.name)
          #if has(item.link) [ — #link-label(item.link, "Repo")]
        ],
        location: "",
        date: "",
        description: if item.technologies.len() > 0 {
          safe(item.technologies.join(", "))
        } else {
          ""
        },
      )
      #resume-item[
        #set text(size: body-size)
        #if has(item.description) [
          #safe(item.description)
        ]
        #set list(indent: 0.8em, body-indent: 0.45em, spacing: spacing * 0.28)
        #for bullet in item.bullets [
          - #safe(bullet)
        ]
      ]
    ]
  ] else if sec == "skills" and skills.len() > 0 [
    = #label-for("skills")
    #for group in skills [
      #block(above: 0.15em, below: 0.22em)[
        #set text(size: body-size)
        #resume-skill-item(safe(group.category), group.items.map(safe))
      ]
    ]
  ] else if sec == "education" and education.len() > 0 [
    = #label-for("education")
    #for edu-item in education [
      #resume-entry(
        title: safe(edu-item.degree),
        location: safe(edu-item.location),
        date: safe(edu-item.dates),
        description: safe(edu-item.institution),
      )
      #if has(edu-item.details) [
        #resume-item[
          #set text(size: body-size)
          #safe(edu-item.details)
        ]
      ]
    ]
  ] else if sec == "certifications" and certifications.len() > 0 [
    = #label-for("certifications")
    #for certification in certifications [
      #resume-certification(
        [
          #safe(certification.name)
          #if has(certification.issuer) [ — #safe(certification.issuer)]
          #if has(certification.link) [ · #link-label(certification.link, label-for("credential"))]
        ],
        safe(certification.date),
      )
    ]
  ] else if sec == "languages" and languages.len() > 0 [
    = #label-for("languages")
    #for language in languages [
      #block(above: 0.1em, below: 0.15em)[
        *#safe(language.name)* #h(1fr) #safe(language.level)
      ]
    ]
  ] else if sec == "references" and references.len() > 0 [
    = #label-for("references")
    #for item in references [
      #let parts = ()
      #if has(item.at("role", default: none)) { parts.push(safe(item.role)) }
      #if has(item.at("company", default: none)) { parts.push(safe(item.company)) }
      #if has(item.at("contact", default: none)) { parts.push(safe(item.contact)) }
      #block(above: 0.1em, below: 0.18em)[
        *#safe(item.name)*: #parts.join(" · ")
      ]
    ]
  ]
]

#if include-availability and has(availability-text) [
  = #label-for("availability")
  #block(above: 0.2em)[#safe(availability-text)]
]
