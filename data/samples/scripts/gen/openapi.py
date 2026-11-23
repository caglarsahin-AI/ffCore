"""Superset OpenAPI subset for 05b's "publish OpenAPI as MCP" test (plan/05 A3).

Hand-written subset modelled on Superset's /api/v1 endpoints; NOT a verbatim copy of
a real /api/v1/_openapi output (no external access here). 05b checks it against the
pinned Superset version. Which operations need approval (create chart, add to
dashboard) is a tool_actions setting, so it is documented in README, not in the spec.

Also the Jira tool sample of 16-2 (`openapi/jira.yaml`): written here like every other
sample file so the committed tree is exactly the generator's output (13a-8).
"""

import json
import random
import re
from pathlib import Path

from . import write_text

_PLAIN = re.compile(r"^[A-Za-z/][A-Za-z0-9_./{}-]*$")
_RESERVED = {"true", "false", "null", "yes", "no", "on", "off", "y", "n", "~"}


def _scalar(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    s = str(v)
    if _PLAIN.match(s) and s.lower() not in _RESERVED:
        return s
    return json.dumps(s, ensure_ascii=False)  # JSON string is valid YAML


def to_yaml(node, indent: int = 0) -> list[str]:
    """Minimal block-style YAML emitter for dict/list/scalar trees (deterministic)."""
    pad = " " * indent
    lines: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            key = _scalar(k)
            if isinstance(v, (dict, list)) and v:
                lines.append(f"{pad}{key}:")
                lines.extend(to_yaml(v, indent + 2))
            else:
                if isinstance(v, dict):
                    value = "{}"
                elif isinstance(v, list):
                    value = "[]"
                else:
                    value = _scalar(v)
                lines.append(f"{pad}{key}: {value}")
    elif isinstance(node, list):
        for item in node:
            if isinstance(item, (dict, list)) and item:
                sub = to_yaml(item, indent + 2)
                lines.append(f"{pad}- {sub[0].lstrip()}")
                lines.extend(sub[1:])
            else:
                lines.append(f"{pad}- {_scalar(item)}")
    else:
        lines.append(f"{pad}{_scalar(node)}")
    return lines


def _pk() -> dict:
    return {"name": "pk", "in": "path", "required": True, "schema": {"type": "integer"}}


def _ok(description: str, ref: str) -> dict:
    return {
        "200": {
            "description": description,
            "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{ref}"}}},
        }
    }


SPEC = {
    "openapi": "3.0.3",
    "info": {
        "title": "Superset API (FFCore örnek alt kümesi)",
        "version": "1.0.0-sample",
        "description": "Agent aracı olarak yayınlamak için seçilmiş 6 Superset işlemi. Sentetik "
        "örnek; gerçek Superset sürümüyle 05b'de doğrulanır.",
    },
    "servers": [{"url": "http://superset.ornek.local"}],
    "security": [{"bearerAuth": []}],
    "paths": {
        "/api/v1/dashboard/": {
            "get": {
                "operationId": "searchDashboards",
                "summary": "Dashboard ara",
                "description": "Başlığa göre dashboard arar.",
                "parameters": [
                    {
                        "name": "q",
                        "in": "query",
                        "required": False,
                        "description": "Rison biçiminde filtre, ör. "
                        "(filters:!((col:dashboard_title,opr:ct,value:yatak)))",
                        "schema": {"type": "string"},
                    }
                ],
                "responses": _ok("Dashboard listesi", "DashboardList"),
            },
        },
        "/api/v1/chart/": {
            "get": {
                "operationId": "listCharts",
                "summary": "Chart listele",
                "description": "Chart'ları ada ve dataset'e göre listeler.",
                "parameters": [
                    {
                        "name": "q",
                        "in": "query",
                        "required": False,
                        "description": "Rison biçiminde filtre ve sayfalama.",
                        "schema": {"type": "string"},
                    }
                ],
                "responses": _ok("Chart listesi", "ChartList"),
            },
            "post": {
                "operationId": "createChart",
                "summary": "Chart oluştur",
                "description": "Bir dataset üzerinde yeni chart oluşturur.",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/ChartCreate"}}
                    },
                },
                "responses": {
                    "201": {
                        "description": "Oluşturulan chart",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ChartRef"}
                            }
                        },
                    }
                },
            },
        },
        "/api/v1/chart/{pk}": {
            "put": {
                "operationId": "addChartToDashboard",
                "summary": "Chart'ı dashboard'a ekle",
                "description": "Chart'ın bağlı olduğu dashboard listesini günceller.",
                "parameters": [_pk()],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/ChartDashboards"}
                        }
                    },
                },
                "responses": _ok("Güncellenen chart", "ChartRef"),
            },
        },
        "/api/v1/chart/{pk}/data/": {
            "get": {
                "operationId": "getChartData",
                "summary": "Chart verisi",
                "description": "Chart'ın sorgu sonucunu döner.",
                "parameters": [_pk()],
                "responses": _ok("Chart verisi", "ChartData"),
            },
        },
        "/api/v1/dataset/{pk}": {
            "get": {
                "operationId": "getDatasetMetrics",
                "summary": "Dataset metrikleri",
                "description": "Dataset'in kolonlarını ve metrik tanımlarını döner.",
                "parameters": [_pk()],
                "responses": _ok("Dataset ayrıntısı", "Dataset"),
            },
        },
    },
    "components": {
        "securitySchemes": {"bearerAuth": {"type": "http", "scheme": "bearer"}},
        "schemas": {
            "DashboardList": {
                "type": "object",
                "properties": {
                    "count": {"type": "integer"},
                    "result": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "integer"},
                                "dashboard_title": {"type": "string"},
                                "url": {"type": "string"},
                            },
                        },
                    },
                },
            },
            "ChartList": {
                "type": "object",
                "properties": {
                    "count": {"type": "integer"},
                    "result": {"type": "array", "items": {"$ref": "#/components/schemas/ChartRef"}},
                },
            },
            "ChartRef": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "slice_name": {"type": "string"},
                    "viz_type": {"type": "string"},
                },
            },
            "ChartCreate": {
                "type": "object",
                "required": ["slice_name", "viz_type", "datasource_id", "datasource_type"],
                "properties": {
                    "slice_name": {"type": "string"},
                    "viz_type": {"type": "string"},
                    "datasource_id": {"type": "integer"},
                    "datasource_type": {"type": "string", "enum": ["table"]},
                    "params": {"type": "string", "description": "JSON metni olarak chart ayarları"},
                },
            },
            "ChartDashboards": {
                "type": "object",
                "required": ["dashboards"],
                "properties": {"dashboards": {"type": "array", "items": {"type": "integer"}}},
            },
            "ChartData": {
                "type": "object",
                "properties": {
                    "result": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "rowcount": {"type": "integer"},
                                "data": {"type": "array", "items": {"type": "object"}},
                            },
                        },
                    }
                },
            },
            "Dataset": {
                "type": "object",
                "properties": {
                    "result": {
                        "type": "object",
                        "properties": {
                            "table_name": {"type": "string"},
                            "columns": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "column_name": {"type": "string"},
                                        "type": {"type": "string"},
                                    },
                                },
                            },
                            "metrics": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "metric_name": {"type": "string"},
                                        "expression": {"type": "string"},
                                        "description": {"type": "string"},
                                    },
                                },
                            },
                        },
                    }
                },
            },
        },
    },
}


# 16-2 tool sample: four Jira Server/Data Center REST v2 operations published as agent tools
# through 05b (search and get read; create and comment write, published with approval).
# Synthetic: no real Jira address, tests talk to a local fake.
JIRA = {
    "openapi": "3.0.3",
    "info": {
        "title": "Jira API (FFCore örnek alt kümesi)",
        "version": "1.0.0-sample",
        "description": "Agent aracı olarak yayınlamak için seçilmiş 4 Jira Server/Data Center "
        "işlemi (REST v2). Sentetik örnek (paket 16): issue ara ve getir okuma; "
        "issue oluştur ve yorum ekle yazma işlemidir, 05'te yayınlanırken onaylı "
        "(requires_approval) seçilir. Gerçek bir Jira adresi içermez; testler "
        "yerel sahte sunucuya bağlanır.",
    },
    "servers": [{"url": "http://jira.ornek.local"}],
    "security": [{"bearerAuth": []}],
    "paths": {
        "/rest/api/2/search": {
            "get": {
                "operationId": "searchIssues",
                "summary": "Issue ara",
                "description": "JQL ile issue arar; yalnız özet alanlar döner.",
                "parameters": [
                    {
                        "name": "jql",
                        "in": "query",
                        "required": True,
                        "description": "JQL sorgusu, ör. project "
                        '= OPS AND text ~ "zaman '
                        'aşımı" ORDER BY updated '
                        "DESC",
                        "schema": {"type": "string"},
                    },
                    {
                        "name": "maxResults",
                        "in": "query",
                        "required": False,
                        "description": "En fazla dönecek issue "
                        "sayısı (varsayılan 20, "
                        "üst sınır 50).",
                        "schema": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20},
                    },
                    {
                        "name": "fields",
                        "in": "query",
                        "required": False,
                        "description": "Virgülle ayrılmış alan listesi.",
                        "schema": {
                            "type": "string",
                            "default": "summary,status,resolution,updated",
                        },
                    },
                ],
                "responses": {
                    "200": {
                        "description": "Issue listesi",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/SearchResult"}
                            }
                        },
                    }
                },
            }
        },
        "/rest/api/2/issue/{issueKey}": {
            "get": {
                "operationId": "getIssue",
                "summary": "Issue getir",
                "description": "Tek issue'yu açıklama, çözüm ve yorumlarıyla getirir.",
                "parameters": [
                    {
                        "name": "issueKey",
                        "in": "path",
                        "required": True,
                        "description": "Issue anahtarı, ör. OPS-142",
                        "schema": {"type": "string", "pattern": "^[A-Z][A-Z0-9]+-[0-9]+$"},
                    }
                ],
                "responses": {
                    "200": {
                        "description": "Issue",
                        "content": {
                            "application/json": {"schema": {"$ref": "#/components/schemas/Issue"}}
                        },
                    },
                    "404": {"description": "Issue yok ya da görme yetkisi yok"},
                },
            }
        },
        "/rest/api/2/issue": {
            "post": {
                "operationId": "createIssue",
                "summary": "Issue oluştur (onaylı)",
                "description": "Yeni issue açar. Yazma işlemi: yayınlarken onay zorunlu seçilir.",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/IssueCreate"}}
                    },
                },
                "responses": {
                    "201": {
                        "description": "Oluşan issue",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/IssueRef"}
                            }
                        },
                    }
                },
            }
        },
        "/rest/api/2/issue/{issueKey}/comment": {
            "post": {
                "operationId": "addComment",
                "summary": "Yorum ekle (onaylı)",
                "description": "Issue'ya yorum ekler. "
                "Yazma işlemi: "
                "yayınlarken onay "
                "zorunlu seçilir.",
                "parameters": [
                    {
                        "name": "issueKey",
                        "in": "path",
                        "required": True,
                        "description": "Issue anahtarı",
                        "schema": {"type": "string", "pattern": "^[A-Z][A-Z0-9]+-[0-9]+$"},
                    }
                ],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/CommentCreate"}
                        }
                    },
                },
                "responses": {
                    "201": {
                        "description": "Eklenen yorum",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/CommentRef"}
                            }
                        },
                    }
                },
            }
        },
    },
    "components": {
        "securitySchemes": {
            "bearerAuth": {
                "type": "http",
                "scheme": "bearer",
                "description": "Jira Server/Data Center kişisel "
                "erişim belirteci (PAT); 05'te "
                "şifreli saklanır.",
            }
        },
        "schemas": {
            "SearchResult": {
                "type": "object",
                "properties": {
                    "total": {"type": "integer"},
                    "issues": {
                        "type": "array",
                        "items": {"$ref": "#/components/schemas/IssueSummary"},
                    },
                },
            },
            "IssueSummary": {
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "fields": {
                        "type": "object",
                        "properties": {
                            "summary": {"type": "string"},
                            "status": {
                                "type": "object",
                                "properties": {"name": {"type": "string"}},
                            },
                            "resolution": {
                                "type": "object",
                                "nullable": True,
                                "properties": {"name": {"type": "string"}},
                            },
                            "updated": {"type": "string", "format": "date-time"},
                        },
                    },
                },
            },
            "Issue": {
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "fields": {
                        "type": "object",
                        "properties": {
                            "summary": {"type": "string"},
                            "description": {"type": "string", "nullable": True},
                            "status": {
                                "type": "object",
                                "properties": {"name": {"type": "string"}},
                            },
                            "resolution": {
                                "type": "object",
                                "nullable": True,
                                "properties": {"name": {"type": "string"}},
                            },
                            "comment": {
                                "type": "object",
                                "properties": {
                                    "comments": {
                                        "type": "array",
                                        "items": {
                                            "type": "object",
                                            "properties": {
                                                "body": {"type": "string"},
                                                "created": {
                                                    "type": "string",
                                                    "format": "date-time",
                                                },
                                            },
                                        },
                                    }
                                },
                            },
                        },
                    },
                },
            },
            "IssueCreate": {
                "type": "object",
                "required": ["fields"],
                "properties": {
                    "fields": {
                        "type": "object",
                        "required": ["project", "summary", "issuetype"],
                        "properties": {
                            "project": {
                                "type": "object",
                                "required": ["key"],
                                "properties": {"key": {"type": "string"}},
                            },
                            "summary": {"type": "string", "maxLength": 255},
                            "description": {"type": "string"},
                            "issuetype": {
                                "type": "object",
                                "required": ["name"],
                                "properties": {"name": {"type": "string"}},
                            },
                        },
                    }
                },
            },
            "IssueRef": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "key": {"type": "string"}},
            },
            "CommentCreate": {
                "type": "object",
                "required": ["body"],
                "properties": {"body": {"type": "string", "maxLength": 32000}},
            },
            "CommentRef": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "created": {"type": "string", "format": "date-time"},
                },
            },
        },
    },
}


def generate(rng: random.Random, out: Path, seed: int) -> None:
    write_text(out / "openapi" / "superset.yaml", "\n".join(to_yaml(SPEC)) + "\n")
    write_text(out / "openapi" / "jira.yaml", "\n".join(to_yaml(JIRA)) + "\n")
