// The encoder half of the C API (include/halfrate.h).
#include <cstring>
#include <new>

#include "frame.h"
#include "numeric.h"
#include "encoder.h"
#include "halfrate.h"

struct hr_encoder {
	explicit hr_encoder(halfrate::enc::SignalHistory& h) : encoder(h) {}
	halfrate::enc::Encoder encoder;
	halfrate::enc::SignalHistory* owned_history = nullptr;
};

extern "C" {

hr_encoder* hr_encoder_new(void) {
	halfrate::enc::SignalHistory* h = new (std::nothrow) halfrate::enc::SignalHistory;
	if (!h) return nullptr;
	hr_encoder* e = new (std::nothrow) hr_encoder(*h);
	if (!e) {
		delete h;
		return nullptr;
	}
	e->owned_history = h;
	halfrate::enc::encoder_init(e->encoder);
	return e;
}

void hr_encoder_free(hr_encoder* e) {
	if (!e) return;
	delete e->owned_history;
	delete e;
}

// N8: an encoder in caller memory (mem: hr_encoder_size() bytes, 8-byte aligned; history: hr_history_size() bytes).
size_t hr_encoder_size(void) { return sizeof(hr_encoder); }
size_t hr_history_size(void) { return sizeof(halfrate::enc::SignalHistory); }
hr_encoder* hr_encoder_init_at(void* mem, void* history) {
	hr_encoder* e = new (mem) hr_encoder(*static_cast<halfrate::enc::SignalHistory*>(history));
	halfrate::enc::encoder_init(e->encoder);
	return e;
}

int hr_encoder_set(hr_encoder* e, const char* name, double value) {
	if (!e || !name) return -1;
	if (!halfrate::enc::set_option(e->encoder.options, name, value)) return -1;
	e->encoder.transitions_dirty = true;
	return 0;
}

void hr_encode(hr_encoder* e, const int16_t* pcm, uint8_t* frame) {
	using namespace halfrate;
	if (!e || !pcm || !frame) return;
	core::FrameFields fields;
	enc::encode_frame(e->encoder, pcm, fields);
	uint8_t bits[core::kFrameBits], rotated[core::kFrameBits];
	core::bits_from_fields(fields, bits);
	if (core::to_int32_sat(e->encoder.options.rotated_layout) == 1) {
		core::rotated_from_standard(bits, rotated);
		core::bytes_from_bits(rotated, frame);
	} else {
		core::bytes_from_bits(bits, frame);
	}
}

}  // extern "C"
