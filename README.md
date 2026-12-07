# Dify MinIO 文件存储插件

这个插件提供两个工具：

- **上传文件到 MinIO**：接收开始节点的 `array[file]`，逐个上传到指定存储桶，可指定对象前缀。
- **列出 MinIO 文件**：列出存储桶中的对象，并为每个对象生成公开访问 URL。

## 配置

在 Dify 插件设置中填写 MinIO 地址、Access Key、Secret Key、存储桶、是否启用 TLS，以及公开访问基地址。测试桶默认为 `hkai`，公开地址默认为 `http://10.200.16.24:9000`，可按 `credentials.json` 中的 `api` 修改；`path` 不参与处理。存储桶需要预先创建，并确保凭据具有对象上传、列举和读取权限。

## 在 Dify 中使用

在工作流中添加 **上传文件到 MinIO** 工具，把开始节点的 `array[file]` 映射到 `files` 参数。工具逐个上传数组中的文件并返回对象名称、大小和 ETag。使用 **列出 MinIO 文件** 可按前缀列出桶内对象，并返回 `http://10.200.16.24:9000/{bucket}/{object_name}` 形式的可访问 URL。对象所在桶需允许匿名读取，或由外层网关提供访问控制。

上传单个文件默认限制为 100 MiB；可在工具输入中调整，范围为 1 到 1024 MiB。列表默认最多返回 1000 个对象。直链可访问性取决于桶的匿名读取策略或 MinIO 前置网关权限。

## 本地开发

```bash
python -m pip install -r requirements.txt
python -m main
```

使用 Dify 插件打包器对本目录打包后，可安装生成的 `.difypkg` 文件。
