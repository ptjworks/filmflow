SETTINGS = """# Set the budget caps before adding a paid provider.
project: {project}
budget:
  currency: CNY
  total: 0
  per_run_max: 0
providers:
  fake:
    adapter: fake
  # Add a paid provider using your provider model ID and key environment variable.
  # video:
  #   adapter: ark_seedance
  #   model: "<provider model ID>"
  #   api_key_env: VIDEO_API_KEY
  #   max_in_flight: 1
  #   prices:
  #     480p:
  #       tokens_per_second: "<from the provider's price page>"
  #       per_million_tokens: "<from the provider's price page>"
  #     1080p:
  #       tokens_per_second: "<from the provider's price page>"
  #       per_million_tokens: "<from the provider's price page>"
rules:
  redo_limit: 2
  filter_resubmits: 5
  banned_terms: {{}}
"""

MANIFEST = """# Shots run in list order. Add rows here or in manifest.d/*.yaml.
version: 1
defaults:
  provider: fake
  ratio: "16:9"
  audio: false
shots: []
  # Replace the empty list above with a list of shots, for example:
  # - id: opening
  #   title: Morning light
  #   mode: first
  #   first: keyframes/opening.png
  #   prompt: prompts/video/opening.txt
  #   gen_seconds: 5
  #   edit_seconds: 3.5
  #   checks: [static_camera]
"""
