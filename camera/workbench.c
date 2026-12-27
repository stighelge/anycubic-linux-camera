// SPDX-License-Identifier: MIT
// Install the camera extension only on the local Workbench view.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdlib.h>
#include <string.h>
#include <webkit2/webkit2.h>

static char *endpoint;
static const char document[] = "pages://localhost/Workbench/index.html";

__attribute__((constructor)) static void save_endpoint(void) {
    const char *s = getenv("AC2_ENDPOINT");
    if (s) {
        endpoint = strdup(s);
        unsetenv("AC2_ENDPOINT");
        // This extension belongs to Slicer only, not to WebKit and shell children.
        const char *preload = getenv("LD_PRELOAD");
        if (preload && strchr(preload, ':'))
            setenv("LD_PRELOAD", strchr(preload, ':') + 1, 1);
        else
            unsetenv("LD_PRELOAD");
    }
}

static void release_script(gpointer script) {
    webkit_user_script_unref(script);
}

static void add_camera(WebKitWebView *view) {
    const char *path = g_getenv("AC2_SCRIPT");
    if (!path || !endpoint || !g_str_has_prefix(endpoint, "http://127.0.0.1:") ||
        strspn(endpoint, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.:/_-") != strlen(endpoint))
        return;
    g_autofree char *body = NULL;
    if (!g_file_get_contents(path, &body, NULL, NULL)) return;
    g_autofree char *js = g_strdup_printf(
        "if(location.href.split(/[?#]/)[0]==='%s'){(%s)('%s')}", document, body, endpoint);
    WebKitUserContentManager *manager = webkit_web_view_get_user_content_manager(view);
    WebKitUserScript *old = g_object_get_data(G_OBJECT(manager), "ac2-script");
    if (old) webkit_user_content_manager_remove_script(manager, old);
    WebKitUserScript *script = webkit_user_script_new(js, WEBKIT_USER_CONTENT_INJECT_TOP_FRAME,
        WEBKIT_USER_SCRIPT_INJECT_AT_DOCUMENT_START, NULL, NULL);
    webkit_user_content_manager_add_script(manager, script);
    g_object_set_data_full(G_OBJECT(manager), "ac2-script", script, release_script);
}

void webkit_web_view_load_uri(WebKitWebView *view, const char *uri) {
    void (*load)(WebKitWebView *, const char *) = dlsym(RTLD_NEXT, __func__);
    size_t n = sizeof(document) - 1;
    if (uri && !strncmp(uri, document, n) && (!uri[n] || uri[n]=='?' || uri[n]=='#'))
        add_camera(view);
    load(view, uri);
}
