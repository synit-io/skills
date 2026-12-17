agent "root" {
  model       = "ollama/fixture"
  description = "Inspect synthetic numbers"
  instruction = "Use only the supplied numbers."

  toolset "calculator" {}
}
