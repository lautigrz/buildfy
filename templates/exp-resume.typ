#import "@preview/exp-resume:0.3.0": *

#let data = json("data.json")
#let layout = data.at("layout", default: (:))
#let schema = data.at("schema", default: (:))
#let body-size = layout.at("font_size", default: 10.0) * 1pt
#let leading = layout.at("leading", default: 0.52) * 1em
#let spacing = layout.at("spacing", default: 0.72) * 1em
#let margin-x = layout.at("margin_x", default: 1.35) * 1cm
#let margin-y = layout.at("margin_y", default: 1.2) * 1cm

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

#let safe(value) = if value == none { "" } else { str(value).trim() }
#let has(value) = safe(value) != ""
#let strip-scheme(url) = {
  let clean = safe(url)
  if clean.starts-with("https://") {
    clean.slice(8)
  } else if clean.starts-with("http://") {
    clean.slice(7)
  } else {
    clean
  }
}

#let availability-text = if data.lang == "en" and has(data.personal.at("availability_en", default: none)) {
  safe(data.personal.availability_en)
} else {
  safe(data.personal.at("availability", default: none))
}

#let person-dict = (
  name: safe(data.personal.name),
  location: safe(data.personal.at("location", default: none)),
  phone: safe(data.personal.at("phone", default: none)),
  email: safe(data.personal.email),
  email-text: safe(data.personal.email),
  linkedin: strip-scheme(data.personal.at("linkedin", default: none)),
  linkedin-text: if has(data.personal.at("linkedin", default: none)) { "LinkedIn" } else { "" },
  github: if include-tech-links { strip-scheme(data.personal.at("github", default: none)) } else { "" },
  github-text: if include-tech-links and has(data.personal.at("github", default: none)) { "GitHub" } else { "" },
  personal-site: if include-tech-links { strip-scheme(data.personal.at("portfolio", default: none)) } else { "" },
  personal-site-text: if include-tech-links and has(data.personal.at("portfolio", default: none)) { "Portfolio" } else { "" },
)

#show: resume.with(
  person: person-dict,
  placement: (
    name: center,
    contact: center,
  ),
  page: (
    font: ("New Computer Modern", "Libertinus Serif", "Liberation Serif"),
    font-size: body-size,
    name-size: body-size * 1.95,
    accent-color: "#000000",
    paper: "a4",
    margin: (x: margin-x, y: margin-y),
    lang: data.lang,
  ),
  spacing: (
    line-spacing: leading,
    block-spacing: spacing,
    item-spacing: spacing * 0.55,
    after-header: 0.25em,
    section-rule: 0.5pt,
  ),
)

#let experiences = data.at("experience", default: ())
#let projects = data.at("projects", default: ())
#let skill-groups = data.at("skills", default: ())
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
    #for role-item in experiences [
      #employer(
        company: safe(role-item.company),
        location: safe(role-item.at("location", default: none)),
      )[
        #role(
          title: safe(role-item.title),
          dates: dates-helper(
            start-date: safe(role-item.start),
            end-date: if has(role-item.at("end", default: none)) { safe(role-item.end) } else { label-for("present") },
          ),
        )
        #for bullet in role-item.bullets [
          - #safe(bullet)
        ]
      ]
    ]
  ] else if sec == "projects" and projects.len() > 0 [
    == #label-for("projects")
    #for item in projects [
      #let proj-links = if has(item.at("link", default: none)) {
        let lower-url = lower(safe(item.link))
        let label = if lower-url.contains("github.com") { "GitHub" } else { "Repo" }
        ((url: strip-scheme(item.link), text: label),)
      } else {
        ()
      }
      #project(
        name: safe(item.name),
        technologies: item.technologies.map(safe).join(", "),
        links: proj-links,
      )
      #if has(item.at("description", default: none)) [
        #safe(item.description)
      ]
      #for bullet in item.bullets [
        - #safe(bullet)
      ]
    ]
  ] else if sec == "skills" and skill-groups.len() > 0 [
    == #label-for("skills")
    #for group in skill-groups [
      #skills(
        category: safe(group.category),
        items: group.items.map(safe).join(", "),
      )
    ]
  ] else if sec == "education" and education.len() > 0 [
    == #label-for("education")
    #for edu-item in education [
      #edu(
        institution: safe(edu-item.institution),
        location: safe(edu-item.at("location", default: none)),
        dates: safe(edu-item.at("dates", default: none)),
        degree: safe(edu-item.degree),
      )
      #if has(edu-item.at("details", default: none)) [
        - #safe(edu-item.details)
      ]
    ]
  ] else if sec == "certifications" and certifications.len() > 0 [
    == #label-for("certifications")
    #for cert in certifications [
      #certificates(
        name: safe(cert.name),
        issuer: safe(cert.at("issuer", default: none)),
        url: strip-scheme(cert.at("link", default: none)),
        url-text: if has(cert.at("link", default: none)) { label-for("credential") } else { "" },
        date: safe(cert.at("date", default: none)),
      )
    ]
  ] else if sec == "languages" and languages.len() > 0 [
    == #label-for("languages")
    #for language in languages [
      #skills(
        category: safe(language.name),
        items: safe(language.level),
      )
    ]
  ] else if sec == "references" and references.len() > 0 [
    == #label-for("references")
    #for item in references [
      #let parts = ()
      #if has(item.at("role", default: none)) { parts.push(safe(item.role)) }
      #if has(item.at("company", default: none)) { parts.push(safe(item.company)) }
      #if has(item.at("contact", default: none)) { parts.push(safe(item.contact)) }
      #skills(
        category: safe(item.name),
        items: parts.join(" · "),
      )
    ]
  ]
]

#if include-availability and has(availability-text) [
  == #label-for("availability")
  #safe(availability-text)
]
