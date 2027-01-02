/* Optional raw LZ4 block reader for Painter caches.
 * No I/O, dependencies on project paths, shared state or allocations.
 * The caller owns both non-overlapping buffers.
 */
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#if defined(_WIN32)
#  define SPP_EXPORT __declspec(dllexport)
#else
#  define SPP_EXPORT __attribute__((visibility("default")))
#endif

#define OUTPUT_LIMIT ((size_t)512 * 1024 * 1024)

/* Bound each extension byte against the remaining output capacity before
 * adding it. Read no byte beyond the supplied compressed block. */
static int block_count(const uint8_t *src, size_t length, size_t *at,
                       size_t nibble, size_t available, size_t *result)
{
    size_t value = nibble;
    if (value > available)
        return 0;
    if (value == 15) {
        unsigned extra;
        do {
            if (*at == length)
                return 0;
            extra = src[(*at)++];
            if (extra > available - value)
                return 0;
            value += extra;
        } while (extra == 255);
    }
    *result = value;
    return 1;
}

SPP_EXPORT int spp_lz4_block_v1(const uint8_t *src, size_t length,
                                uint8_t *dst, size_t capacity)
{
    size_t at = 0, out = 0;
    if (!src || !dst || capacity == 0 || capacity > OUTPUT_LIMIT)
        return 0;
    while (at < length) {
        const uint8_t token = src[at++];
        size_t literals, offset, match, start;
        if (!block_count(src,length,&at,token >> 4,capacity-out,&literals))
            return 0;
        if (literals > length-at)
            return 0;
        if (literals) {
            memcpy(dst+out,src+at,literals);
            at += literals;
            out += literals;
        }
        if (at == length)
            break;
        if (length-at < 2 || capacity-out < 4)
            return 0;
        offset = (size_t)src[at] + ((size_t)src[at+1] << 8);
        at += 2;
        if (offset == 0 || offset > out)
            return 0;
        if (!block_count(src,length,&at,token & 15,capacity-out-4,&match))
            return 0;
        match += 4;
        start = out-offset;
        if (offset == 1) {
            memset(dst+out,dst[start],match);
            out += match;
        } else {
            /* Only copy from previously initialized, non-overlapping bytes.
             * With short patterns the available prefix doubles each time. */
            while (match > 0) {
                const size_t known = out-start;
                const size_t count = match < known ? match : known;
                memcpy(dst+out,dst+start,count);
                out += count;
                match -= count;
            }
        }
    }
    return out == capacity;
}
