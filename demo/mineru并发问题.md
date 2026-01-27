https://github.com/opendatalab/MinerU/issues/4345




Bot 回答
```
    vlm-auto-engine 并不支持在单张 GPU 上安全高效的多进程并发（多并发）解析。每个进程都会独立加载大模型，导致显存占用暴涨、资源争抢，最终出现部分任务失败、输出目录为空、甚至引擎崩溃等问题。这是已知的设计限制，和模型单例缓存、显存管理有关 [相关讨论](https://github.com/opendatalab/MinerU/discussions/3913) [官方说明](https://github.com/opendatalab/MinerU/issues/4243)。

    推荐做法：

    高并发场景建议部署独立的 vllm 推理服务（mineru-vllm-server），API 层（mineru-api）通过 HTTP 客户端（backend=vlm-http-client）转发请求到推理服务。这样只加载一次模型，显存利用率高，支持参数如 --max-concurrency、--gpu-memory-utilization、--data-parallel-size 灵活扩展并发和多卡能力 官方参数说明。
    如果必须本地并发，建议限制并发进程数量（如 2-3 个），避免超过显卡可用显存。可用 --gpu-memory-utilization 0.4 控制单进程显存占用，但无法彻底解决资源争抢问题 相关经验。
    多线程/多协程并发在同一进程内不支持，会导致数据混乱或崩溃，只能用多进程，每个进程独立初始化模型，且需在进程启动后再加载模型 官方建议。
    处理大 PDF 时建议用 --max-convert-pages、--start、--end 分批处理，降低显存压力。
    若出现输出目录为空，建议检查日志是否有显存不足、模型加载失败、PDF 转图片失败（如图片 size 为 (0,0)），这些都可能导致任务未正常完成 相关排查。
    常用环境变量和参数：

    CUDA_VISIBLE_DEVICES：指定进程使用的 GPU
    --gpu-memory-utilization：控制单进程显存占用比例
    MINERU_VIRTUAL_VRAM_SIZE：限制 pipeline 后端单进程显存（对 vlm-auto-engine 效果有限）
    MINERU_API_MAX_CONCURRENT_REQUESTS：API 层限制最大并发请求数（对推理进程无直接作用）
    最佳实践：

    推荐 vllm-server + API 分离架构，单卡只加载一次模型，API 层轻量转发，横向扩展更稳定。
    定期重启进程释放显存，监控 GPU 使用率，合理分批处理大文件。
    升级到 MinerU 2.7+，新版本对显存管理和批处理有优化。
    如需进一步定位失败原因，建议收集空输出目录对应任务的详细日志，关注显存、模型加载、PDF 转图片等关键环节。
```