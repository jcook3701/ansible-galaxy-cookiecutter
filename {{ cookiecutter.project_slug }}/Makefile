{%- from '.cookiecutter_includes/registry/_config.j2' import ns with context -%}
{%- import '.cookiecutter_includes/registry/envs/ansible/collection.j2' as collection with context -%}
{%- import '.cookiecutter_includes/makefile/__init__.j2' as makefile_macros with context -%}
{%- do collection.configure(ns) -%}
{{- makefile_macros.makefile.create(ns, include_tool_versions=false) }}
{{ collection.actions(ns) -}}
