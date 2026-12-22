#pragma once
template<typename... A> inline void stub_log(A &&...) {}
#define ESP_LOGI(...) stub_log(__VA_ARGS__)
#define ESP_LOGW(...) stub_log(__VA_ARGS__)
#define ESP_LOGD(...) stub_log(__VA_ARGS__)
#define ESP_LOGCONFIG(...) stub_log(__VA_ARGS__)
#define LOG_PIN(...) stub_log(__VA_ARGS__)
#define LOG_SENSOR(...) stub_log(__VA_ARGS__)
#define LOG_BINARY_SENSOR(...) stub_log(__VA_ARGS__)
#define LOG_TEXT_SENSOR(...) stub_log(__VA_ARGS__)
