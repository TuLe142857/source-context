"""Canonical signature stored on code graph definitions."""

from .node import FunctionNode, TypeDefinitionNode, UASTNode, VariableNode


def extract_function_signature(node: FunctionNode) -> str:
    """Extracts clean function signature string."""
    name = node.name or "unnamed_function"
    return_type = f" -> {node.return_type}" if node.return_type else ""
    async_prefix = "async " if node.is_async else ""

    parameters_lst: list[str] = []
    for child in node.children:
        if isinstance(child, VariableNode) and child.kind == "parameter":
            param_str = f"{child.name}: {child.data_type or 'Any'}"
            if child.initial_value:
                param_str += f" = {child.initial_value}"
            parameters_lst.append(param_str)

    params_str = ", ".join(parameters_lst)
    return f"{async_prefix}def {name}({params_str}){return_type}"


def extract_class_signature(node: TypeDefinitionNode) -> str:
    """Extracts clean class/type signature string."""
    name = node.name or "unnamed_class"
    base_types_str = f"({', '.join(node.base_types)})" if node.base_types else ""
    return f"class {name}{base_types_str}"


def extract_node_signature(node: UASTNode) -> str:
    """Routes signature extraction based on UAST node type."""
    if isinstance(node, FunctionNode):
        return extract_function_signature(node)
    elif isinstance(node, TypeDefinitionNode):
        return extract_class_signature(node)
    return f"construct {node.name or 'unnamed'}"
