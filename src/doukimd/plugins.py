"""
title: Collect namespaced context and managed artifacts from enabled plugins.
"""

from __future__ import annotations

import re

from collections.abc import Mapping
from dataclasses import dataclass, replace
from importlib.metadata import entry_points
from pathlib import Path
from types import MappingProxyType

import pluggy

from public import private, public
from pydantic import ConfigDict, JsonValue, TypeAdapter
from typeguard import TypeCheckError

from doukimd.config import freeze_metadata
from doukimd.errors import BuildError
from doukimd.models import Config, PageRecord
from doukimd.routing import safe_key
from doukimd.runtime import typechecked

hookspec = pluggy.HookspecMarker('doukimd')
hookimpl = pluggy.HookimplMarker('doukimd')
JSON_CONTEXT = TypeAdapter(
    dict[str, JsonValue], config=ConfigDict(allow_inf_nan=False)
)


@public
@typechecked
@dataclass(frozen=True)
class PluginInput:
    """
    title: Provide the planned site to a trusted plugin before rendering.
    attributes:
      config: Isolated copy of validated settings for this invocation.
      root: Resolved project directory for reading source inputs.
      catalog: Immutable records for authored and generated pages.
      collections: Named selections referencing the same records.
      data: Read-only snapshot of configured data files.
    """

    config: Config
    root: Path
    catalog: tuple[PageRecord, ...]
    collections: Mapping[str, tuple[PageRecord, ...]]
    data: Mapping[str, object]

    def __post_init__(self) -> None:
        """
        title: Detach mutable input mappings while preserving page identities.
        """
        object.__setattr__(
            self, 'collections', MappingProxyType(dict(self.collections))
        )
        object.__setattr__(self, 'data', freeze_metadata(dict(self.data)))


@public
@typechecked
@dataclass(frozen=True)
class GeneratedArtifact:
    """
    title: Describe a file to publish through the managed output transaction.
    attributes:
      path: Unescaped output-relative POSIX filename.
      content: Complete immutable file bytes.
    """

    path: str
    content: bytes

    def __post_init__(self) -> None:
        """
        title: Require a portable path and immutable bytes on every platform.
        """
        if not safe_key(self.path) or any(
            part.endswith((' ', '.'))
            or re.search(r'[<>?"*|\ud800-\udfff]', part)
            or re.fullmatch(
                r'CON|CONIN\$|CONOUT\$|PRN|AUX|NUL|(?:COM|LPT)[1-9¹²³]',
                part.split('.')[0].rstrip().upper(),
            )
            for part in self.path.split('/')
        ):
            raise ValueError(f'Unsafe artifact path: {self.path!r}')
        if not isinstance(self.content, bytes):
            raise TypeError('Artifact content must be bytes')


@public
@typechecked
@dataclass(frozen=True)
class PluginContribution:
    """
    title: Return one context namespace and its associated files together.
    attributes:
      context: JSON-compatible mapping, snapshotted recursively.
      artifacts: Files to register before link validation.
    """

    context: Mapping[str, object]
    artifacts: tuple[GeneratedArtifact, ...] = ()

    def __post_init__(self) -> None:
        """
        title: Validate and freeze context before another provider runs.
        """
        values = JSON_CONTEXT.validate_python(dict(self.context), strict=True)
        object.__setattr__(self, 'context', freeze_metadata(values))


@private
@typechecked
@dataclass(frozen=True)
class CollectedContributions:
    """
    title: Preserve namespaces and duplicate paths for collision checks.
    attributes:
      context: Template data keyed by configured plugin name.
      artifacts: Files in provider order, including potential duplicates.
    """

    context: dict[str, object]
    artifacts: tuple[GeneratedArtifact, ...]


@private
class ContextHooks:
    """
    title: Supported plugin hooks, mutually exclusive per provider.
    """

    @hookspec
    @typechecked
    def doukimd_context(self, config: Config) -> dict[str, object]:
        """
        title: Provide data under the plugin's own template namespace.
        parameters:
          config: Validated project settings.
        returns: Plugin-specific template data.
        """
        return {}

    @hookspec
    @typechecked
    def doukimd_contribute(self, input: PluginInput) -> PluginContribution:
        """
        title: Contribute context and files from a single snapshot.
        parameters:
          input: Planned pages, settings and data for this invocation.
        returns: Plugin-owned context and managed artifacts.
        """
        return PluginContribution({})


@private
@typechecked
def invoke_provider(
    provider: object, config: Config, plan: PluginInput | None
) -> PluginContribution:
    """
    title: Validate one provider before invoking its only supported hook.
    parameters:
      provider: Loaded Python entry point.
      config: Site configuration.
      plan: Site inputs, absent for the legacy context-only API.
    returns: One contribution with validated data and files.
    """
    manager = pluggy.PluginManager('doukimd')
    manager.add_hookspecs(ContextHooks)
    manager.register(provider)
    manager.check_pending()
    hooks = manager.get_hookcallers(provider) or []
    if (
        len(hooks) != 1
        or not hooks[0].has_spec()
        or len(hooks[0].get_hookimpls()) != 1
    ):
        raise ValueError(
            'Provide exactly one doukimd_context or doukimd_contribute hook'
        )
    # Frozen Pydantic settings still contain mutable lists and dictionaries.
    settings = config.model_copy(deep=True)
    hook = hooks[0]
    if hook.name == 'doukimd_context':
        results = hook(config=settings)
        if len(results) == 1 and isinstance(results[0], dict):
            return PluginContribution(results[0])
        raise ValueError('doukimd_context must return a JSON mapping')
    if plan is None:
        raise ValueError('doukimd_contribute requires a planned site')
    results = hook(input=replace(plan, config=settings))
    if len(results) != 1 or not isinstance(results[0], PluginContribution):
        raise ValueError('doukimd_contribute must return a PluginContribution')
    return results[0]


@private
@typechecked
def template_value(value: object) -> object:
    """
    title: Restore ordinary JSON containers for templates and legacy callers.
    parameters:
      value: Frozen plugin context value.
    returns: Detached data compatible with Jinja JSON serialization.
    """
    if isinstance(value, Mapping):
        return {k: template_value(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [template_value(item) for item in value]
    return value


@private
@typechecked
def load_contributions(
    config: Config, plan: PluginInput | None
) -> CollectedContributions:
    """
    title: Invoke each explicitly configured provider once in order.
    parameters:
      config: Project settings listing enabled names.
      plan: Complete inputs when building a site.
    returns: Validated namespaces and artifacts awaiting route checks.
    """
    context: dict[str, object] = {}
    artifacts: list[GeneratedArtifact] = []
    available = entry_points(group='doukimd.plugins') if config.plugins else ()
    for name in config.plugins:
        matches = [entry for entry in available if entry.name == name]
        if not matches:
            raise BuildError('plugins', f'Plugin is not installed: {name}')
        if len(matches) != 1:
            raise BuildError('plugins', f'Ambiguous plugin: {name}')
        try:
            result = invoke_provider(matches[0].load(), config, plan)
        except (
            ImportError,
            AttributeError,
            LookupError,
            OSError,
            RuntimeError,
            ValueError,
            TypeError,
            TypeCheckError,
            pluggy.PluginValidationError,
        ) as error:
            raise BuildError('plugins', f'{name}: {error}') from error
        context[name] = template_value(result.context)
        artifacts.extend(result.artifacts)
    return CollectedContributions(context, tuple(artifacts))


@private
@typechecked
def collect_plugin_contributions(input: PluginInput) -> CollectedContributions:
    """
    title: Collect site contributions before planning artifact destinations.
    parameters:
      input: Catalog and data from this build.
    returns: Template namespaces and generated files.
    """
    return load_contributions(input.config, input)


@public
@typechecked
def plugin_context(config: Config) -> dict[str, object]:
    """
    title: Load legacy context-only providers without a site plan.
    parameters:
      config: Validated settings listing context providers.
    returns: JSON-compatible namespaces in configuration order.
    raises:
      BuildError: A provider is invalid or requires a complete site plan.
    """
    return load_contributions(config, None).context
