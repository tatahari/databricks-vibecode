"""Generate Databricks Jobs / Workflow JSON definitions."""

import json

from solutionagent.config import AgentConfig
from solutionagent.tools.registry import register_tool
from solutionagent.utils.file_io import ensure_output_dir, safe_write

TOOL_DEFINITION = {
    "name": "generate_workflow_json",
    "description": (
        "Generate a Databricks Jobs/Workflow JSON definition following the Jobs API 2.1 "
        "format. Creates multi-task DAG workflows with task dependencies, cluster configs, "
        "schedules, and notifications."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "filename": {
                "type": "string",
                "description": "Output filename (e.g., 'etl_pipeline_workflow.json')",
            },
            "workflow_name": {
                "type": "string",
                "description": "Name of the Databricks job/workflow",
            },
            "tasks": {
                "type": "array",
                "description": "List of task definitions in the workflow DAG",
                "items": {
                    "type": "object",
                    "properties": {
                        "task_key": {
                            "type": "string",
                            "description": "Unique task identifier",
                        },
                        "description": {
                            "type": "string",
                            "description": "What this task does",
                        },
                        "notebook_path": {
                            "type": "string",
                            "description": "Workspace path to the notebook",
                        },
                        "depends_on": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "task_keys this task depends on",
                        },
                        "cluster_key": {
                            "type": "string",
                            "description": "Reference to a job_cluster_key, or 'serverless'",
                        },
                        "parameters": {
                            "type": "object",
                            "description": "Base parameters for the notebook",
                        },
                        "timeout_seconds": {
                            "type": "integer",
                            "description": "Task timeout in seconds",
                        },
                        "max_retries": {
                            "type": "integer",
                            "description": "Number of retries on failure",
                        },
                    },
                    "required": ["task_key", "notebook_path"],
                },
            },
            "job_clusters": {
                "type": "array",
                "description": "Shared job cluster definitions",
                "items": {
                    "type": "object",
                    "properties": {
                        "job_cluster_key": {"type": "string"},
                        "spark_version": {"type": "string"},
                        "node_type_id": {"type": "string"},
                        "num_workers": {"type": "integer"},
                        "autoscale": {
                            "type": "object",
                            "properties": {
                                "min_workers": {"type": "integer"},
                                "max_workers": {"type": "integer"},
                            },
                        },
                    },
                    "required": ["job_cluster_key"],
                },
            },
            "schedule": {
                "type": "object",
                "description": "Cron schedule for the workflow",
                "properties": {
                    "quartz_cron_expression": {"type": "string"},
                    "timezone_id": {"type": "string"},
                    "pause_status": {
                        "type": "string",
                        "enum": ["PAUSED", "UNPAUSED"],
                    },
                },
            },
            "tags": {
                "type": "object",
                "description": "Key-value tags for the job",
            },
            "max_concurrent_runs": {
                "type": "integer",
                "description": "Maximum concurrent runs. Defaults to 1.",
            },
        },
        "required": ["filename", "workflow_name", "tasks"],
    },
}


def handle_generate_workflow(
    filename: str,
    workflow_name: str,
    tasks: list[dict],
    job_clusters: list[dict] | None = None,
    schedule: dict | None = None,
    tags: dict | None = None,
    max_concurrent_runs: int = 1,
) -> str:
    output_dir = ensure_output_dir(AgentConfig().output_dir)

    # Build tasks in Jobs API 2.1 format
    api_tasks = []
    for task in tasks:
        api_task: dict = {
            "task_key": task["task_key"],
            "notebook_task": {
                "notebook_path": task["notebook_path"],
            },
        }
        if task.get("parameters"):
            api_task["notebook_task"]["base_parameters"] = task["parameters"]
        if task.get("depends_on"):
            api_task["depends_on"] = [
                {"task_key": dep} for dep in task["depends_on"]
            ]
        if task.get("description"):
            api_task["description"] = task["description"]
        if task.get("cluster_key"):
            if task["cluster_key"] == "serverless":
                api_task["environment_key"] = "default"
            else:
                api_task["job_cluster_key"] = task["cluster_key"]
        if task.get("timeout_seconds"):
            api_task["timeout_seconds"] = task["timeout_seconds"]
        if task.get("max_retries"):
            api_task["max_retries"] = task["max_retries"]
        api_tasks.append(api_task)

    workflow = {
        "name": workflow_name,
        "tasks": api_tasks,
        "max_concurrent_runs": max_concurrent_runs,
    }

    if job_clusters:
        api_clusters = []
        for jc in job_clusters:
            cluster = {"job_cluster_key": jc["job_cluster_key"]}
            new_cluster: dict = {}
            if jc.get("spark_version"):
                new_cluster["spark_version"] = jc["spark_version"]
            if jc.get("node_type_id"):
                new_cluster["node_type_id"] = jc["node_type_id"]
            if jc.get("num_workers") is not None:
                new_cluster["num_workers"] = jc["num_workers"]
            if jc.get("autoscale"):
                new_cluster["autoscale"] = jc["autoscale"]
            if new_cluster:
                cluster["new_cluster"] = new_cluster
            api_clusters.append(cluster)
        workflow["job_clusters"] = api_clusters

    if schedule:
        workflow["schedule"] = schedule
    if tags:
        workflow["tags"] = tags

    content = json.dumps(workflow, indent=2)
    file_path = safe_write(output_dir, filename, content)
    return (
        f"Workflow '{workflow_name}' saved to {file_path} "
        f"({len(api_tasks)} tasks)"
    )


register_tool(TOOL_DEFINITION, handle_generate_workflow)
