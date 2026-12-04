#include <iostream>
#include <vector>
#include <algorithm>
#include <cmath>

#include <opencv2/opencv.hpp>

#include <onnxruntime_cxx_api.h>


// ============================================================
// SETTINGS
// ============================================================

const int MOBILENET_SIZE = 224;
const int YOLO_SIZE = 640;

const float CONTAMINATION_THRESHOLD = 0.20f;
const float YOLO_CONF_THRESHOLD = 0.20f;
const float YOLO_NMS_THRESHOLD = 0.45f;


// ============================================================
// HELPER: SOFTMAX
// ============================================================

std::vector<float> softmax(const float* logits, int size)
{
    std::vector<float> probabilities(size);

    float max_logit = logits[0];

    for (int i = 1; i < size; i++)
    {
        max_logit = std::max(max_logit, logits[i]);
    }

    float sum = 0.0f;

    for (int i = 0; i < size; i++)
    {
        probabilities[i] = std::exp(logits[i] - max_logit);
        sum += probabilities[i];
    }

    for (int i = 0; i < size; i++)
    {
        probabilities[i] /= sum;
    }

    return probabilities;
}


// ============================================================
// MAIN
// ============================================================

int main()
{
    std::cout << "========================================" << std::endl;
    std::cout << "Edge Inference Pipeline Starting" << std::endl;
    std::cout << "========================================" << std::endl;


    // ========================================================
    // OPEN VIDEO
    // ========================================================

    cv::VideoCapture cap("../../Debris.mp4");

    if (!cap.isOpened())
    {
        std::cerr << "ERROR: Could not open video." << std::endl;
        return 1;
    }


    // ========================================================
    // ONNX RUNTIME SETUP
    // ========================================================

    Ort::Env env(
        ORT_LOGGING_LEVEL_WARNING,
        "EdgeInference"
    );

    Ort::SessionOptions session_options;

    session_options.SetIntraOpNumThreads(1);


    // ========================================================
    // LOAD MOBILENET
    // ========================================================

    Ort::Session mobilenet_session(
        env,
        L"../models/mobilenet_binary_int8.onnx",
        session_options
    );

    std::cout << "MobileNet INT8 loaded." << std::endl;


    // ========================================================
    // LOAD YOLO
    // ========================================================

    Ort::Session yolo_session(
        env,
        L"../models/best_nano_int8.onnx",
        session_options
    );

    std::cout << "YOLO INT8 loaded." << std::endl;


    // ========================================================
    // FIND INPUT / OUTPUT NAMES
    // ========================================================

    Ort::AllocatorWithDefaultOptions allocator;
Ort::MemoryInfo memory_info =
    Ort::MemoryInfo::CreateCpu(
        OrtArenaAllocator,
        OrtMemTypeDefault
    );
    auto mobilenet_input_name_alloc =
        mobilenet_session.GetInputNameAllocated(0, allocator);

    auto mobilenet_output_name_alloc =
        mobilenet_session.GetOutputNameAllocated(0, allocator);

    const char* mobilenet_input_name =
        mobilenet_input_name_alloc.get();

    const char* mobilenet_output_name =
        mobilenet_output_name_alloc.get();


    auto yolo_input_name_alloc =
        yolo_session.GetInputNameAllocated(0, allocator);

    auto yolo_output_name_alloc =
        yolo_session.GetOutputNameAllocated(0, allocator);

    const char* yolo_input_name =
        yolo_input_name_alloc.get();

    const char* yolo_output_name =
        yolo_output_name_alloc.get();


    // ========================================================
    // SCAN VIDEO
    // ========================================================

    cv::Mat frame;

    int frame_number = 0;

    bool found_contaminated = false;


    while (cap.read(frame))
    {
        frame_number++;

        std::cout << "\n----------------------------------------" << std::endl;
        std::cout << "Checking frame: "
                  << frame_number
                  << std::endl;


        // ====================================================
        // MOBILENET PREPROCESSING
        // ====================================================

        cv::Mat resized;

        cv::resize(
            frame,
            resized,
            cv::Size(
                MOBILENET_SIZE,
                MOBILENET_SIZE
            )
        );

        cv::cvtColor(
            resized,
            resized,
            cv::COLOR_BGR2RGB
        );

        resized.convertTo(
            resized,
            CV_32FC3,
            1.0 / 255.0
        );


        // ImageNet normalization

        const float mean[] =
        {
            0.485f,
            0.456f,
            0.406f
        };

        const float std[] =
        {
            0.229f,
            0.224f,
            0.225f
        };


        for (int y = 0; y < MOBILENET_SIZE; y++)
        {
            for (int x = 0; x < MOBILENET_SIZE; x++)
            {
                cv::Vec3f& pixel =
                    resized.at<cv::Vec3f>(y, x);

                pixel[0] =
                    (pixel[0] - mean[0]) / std[0];

                pixel[1] =
                    (pixel[1] - mean[1]) / std[1];

                pixel[2] =
                    (pixel[2] - mean[2]) / std[2];
            }
        }


        // ====================================================
        // HWC -> CHW
        // ====================================================

        std::vector<float> mobilenet_input(
            3 *
            MOBILENET_SIZE *
            MOBILENET_SIZE
        );

        for (int c = 0; c < 3; c++)
        {
            for (int y = 0; y < MOBILENET_SIZE; y++)
            {
                for (int x = 0; x < MOBILENET_SIZE; x++)
                {
                    mobilenet_input[
                        c *
                        MOBILENET_SIZE *
                        MOBILENET_SIZE +
                        y *
                        MOBILENET_SIZE +
                        x
                    ] =
                        resized.at<cv::Vec3f>(y, x)[c];
                }
            }
        }


        // ====================================================
        // MOBILENET INFERENCE
        // ====================================================

        std::vector<int64_t> mobilenet_input_shape =
        {
            1,
            3,
            MOBILENET_SIZE,
            MOBILENET_SIZE
        };




        Ort::Value mobilenet_input_tensor =
            Ort::Value::CreateTensor<float>(
                memory_info,
                mobilenet_input.data(),
                mobilenet_input.size(),
                mobilenet_input_shape.data(),
                mobilenet_input_shape.size()
            );


        const char* mobilenet_input_names[] =
        {
            mobilenet_input_name
        };

        const char* mobilenet_output_names[] =
        {
            mobilenet_output_name
        };


        auto mobilenet_outputs =
            mobilenet_session.Run(
                Ort::RunOptions{nullptr},
                mobilenet_input_names,
                &mobilenet_input_tensor,
                1,
                mobilenet_output_names,
                1
            );


        float* logits =
            mobilenet_outputs[0].GetTensorMutableData<float>();


        // ====================================================
        // MOBILENET PROBABILITIES
        // ====================================================

        std::vector<float> probabilities =
            softmax(logits, 2);


        float class0_probability =
            probabilities[0];

        float class1_probability =
            probabilities[1];


        std::cout
            << "MobileNet class 0 probability: "
            << class0_probability
            << std::endl;

        std::cout
            << "MobileNet class 1 probability: "
            << class1_probability
            << std::endl;


        // ====================================================
        // CONTAMINATION DECISION
        // ====================================================

        if (class1_probability >=
            CONTAMINATION_THRESHOLD)
        {
            std::cout
                << "MobileNet result: CONTAMINATED"
                << std::endl;

            found_contaminated = true;

            break;
        }
        else
        {
            std::cout
                << "MobileNet result: CLEAN"
                << std::endl;

            std::cout
                << "Skipping YOLO."
                << std::endl;
        }
    }


    // ========================================================
    // IF NO CONTAMINATED FRAME WAS FOUND
    // ========================================================

    if (!found_contaminated)
    {
        std::cout << "\n========================================"
                  << std::endl;

        std::cout
            << "No contaminated frame found."
            << std::endl;

        std::cout
            << "FINAL RESULT: NO DEBRIS"
            << std::endl;

        return 0;
    }


    // ========================================================
    // YOLO PREPROCESSING
    // ========================================================

    cv::Mat yolo_resized;

    cv::resize(
        frame,
        yolo_resized,
        cv::Size(
            YOLO_SIZE,
            YOLO_SIZE
        )
    );

    cv::cvtColor(
        yolo_resized,
        yolo_resized,
        cv::COLOR_BGR2RGB
    );

    yolo_resized.convertTo(
        yolo_resized,
        CV_32FC3,
        1.0 / 255.0
    );


    // ========================================================
    // HWC -> CHW
    // ========================================================

    std::vector<float> yolo_input(
        3 *
        YOLO_SIZE *
        YOLO_SIZE
    );


    for (int c = 0; c < 3; c++)
    {
        for (int y = 0; y < YOLO_SIZE; y++)
        {
            for (int x = 0; x < YOLO_SIZE; x++)
            {
                yolo_input[
                    c *
                    YOLO_SIZE *
                    YOLO_SIZE +
                    y *
                    YOLO_SIZE +
                    x
                ] =
                    yolo_resized.at<cv::Vec3f>(
                        y,
                        x
                    )[c];
            }
        }
    }


    // ========================================================
    // YOLO INFERENCE
    // ========================================================

    std::vector<int64_t> yolo_input_shape =
    {
        1,
        3,
        YOLO_SIZE,
        YOLO_SIZE
    };


    Ort::Value yolo_input_tensor =
        Ort::Value::CreateTensor<float>(
            memory_info,
            yolo_input.data(),
            yolo_input.size(),
            yolo_input_shape.data(),
            yolo_input_shape.size()
        );


    const char* yolo_input_names[] =
    {
        yolo_input_name
    };

    const char* yolo_output_names[] =
    {
        yolo_output_name
    };


    auto yolo_outputs =
        yolo_session.Run(
            Ort::RunOptions{nullptr},
            yolo_input_names,
            &yolo_input_tensor,
            1,
            yolo_output_names,
            1
        );


    float* yolo_data =
        yolo_outputs[0].GetTensorMutableData<float>();


    // ========================================================
    // PARSE YOLO OUTPUT
    //
    // Output shape:
    // [1, 6, 8400]
    //
    // Each prediction:
    // x, y, w, h, confidence, class_score
    // ========================================================

    std::vector<cv::Rect> boxes;

    std::vector<float> confidences;

    std::vector<int> class_ids;


    const int NUM_PREDICTIONS = 8400;


    for (int i = 0;
         i < NUM_PREDICTIONS;
         i++)
    {
        float x =
            yolo_data[
                0 * NUM_PREDICTIONS + i
            ];

        float y =
            yolo_data[
                1 * NUM_PREDICTIONS + i
            ];

        float w =
            yolo_data[
                2 * NUM_PREDICTIONS + i
            ];

        float h =
            yolo_data[
                3 * NUM_PREDICTIONS + i
            ];

        float confidence =
            yolo_data[
                4 * NUM_PREDICTIONS + i
            ];

        float class_score =
            yolo_data[
                5 * NUM_PREDICTIONS + i
            ];


        float final_confidence =
            confidence *
            class_score;


        if (final_confidence >=
            YOLO_CONF_THRESHOLD)
        {
            int x1 =
                static_cast<int>(
                    x - w / 2.0f
                );

            int y1 =
                static_cast<int>(
                    y - h / 2.0f
                );

            int width =
                static_cast<int>(w);

            int height =
                static_cast<int>(h);


            boxes.emplace_back(
                x1,
                y1,
                width,
                height
            );

            confidences.push_back(
                final_confidence
            );

            class_ids.push_back(0);
        }
    }


    std::cout
        << "\nRaw detections: "
        << boxes.size()
        << std::endl;


    // ========================================================
    // NON-MAXIMUM SUPPRESSION
    // ========================================================

    std::vector<int> indices;


    cv::dnn::NMSBoxes(
        boxes,
        confidences,
        YOLO_CONF_THRESHOLD,
        YOLO_NMS_THRESHOLD,
        indices
    );


    std::cout
        << "Detections after NMS: "
        << indices.size()
        << std::endl;


    // ========================================================
    // PRINT DETECTIONS
    // ========================================================

    for (int index : indices)
    {
        std::cout
            << "Detection: class="
            << class_ids[index]
            << ", confidence="
            << confidences[index]
            << ", box="
            << boxes[index]
            << std::endl;
    }


    // ========================================================
    // FINAL RESULT
    // ========================================================

    std::cout << "\n========================================"
              << std::endl;


    if (!indices.empty())
    {
        std::cout
            << "FINAL RESULT: DEBRIS DETECTED"
            << std::endl;
    }
    else
    {
        std::cout
            << "FINAL RESULT: NO DEBRIS"
            << std::endl;
    }


    std::cout << "========================================"
              << std::endl;


    return 0;
}