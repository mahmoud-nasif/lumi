// Update of the FACE BOARD through the XIAO: the PC posts the face firmware (.bin) to http://lumi-head.local/face_ota, the XIAO cuts it
// into frames and sends them over the UART (firmware/common/lumi_ota/lumi_ota_proto.h); the face board writes its other app slot
// and restarts into it. Needs the XIAO built with LUMI_OTA_PASSWORD (same password as the XIAO's own update); the PC tool is
// pc/lumi_app/face_ota.py.
//
//   GET  /face_ota                                     {"face_ota":true,"enabled":bool,"nonce":"<32 hex>"}  (one-time, valid 60 s)
//   POST /face_ota?size=<bytes>&md5=<32 hex>&token=<md5 hex of "<nonce>:<password>">   body = the image, Content-Length = size
//        200 {"ok":true,"bytes":n,"baud":b,"seconds":s}   or   4xx/5xx {"ok":false,"error":"..."}
#pragma once
#include <esp_http_server.h>

esp_err_t faceOtaGet(httpd_req_t *req);
esp_err_t faceOtaPost(httpd_req_t *req);
esp_err_t xiaoOtaPost(httpd_req_t *req);  // POST /xiao_ota, same query and token as /face_ota: the XIAO's own update over HTTP
